"""Scoped topic metadata; no retrieval or automatic semantic classification."""

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from . import Agent, DbBaseModel, KhojUser, UserMemory


def memory_agent_scope(agent_id: int | None) -> tuple[str, Agent | None]:
    """Normalize actual stored identity using the legacy default-agent rule."""
    if agent_id is None:
        return "user-default", None
    agent = Agent.objects.get(pk=agent_id)
    default_id = Agent.objects.filter(name="Khoj").values_list("pk", flat=True).first()
    if agent.pk == default_id:
        return "user-default", None
    return f"agent:{agent.pk}", agent


class MemoryTopic(DbBaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active"
        ARCHIVED = "archived"

    user = models.ForeignKey(KhojUser, on_delete=models.CASCADE)
    agent = models.ForeignKey(Agent, null=True, blank=True, on_delete=models.CASCADE)
    scope_key = models.CharField(max_length=80, blank=True)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    name = models.CharField(max_length=200)
    normalized_name = models.CharField(max_length=200, blank=True)
    canonical_path = models.CharField(max_length=602, blank=True)
    aliases = models.JSONField(default=list, blank=True)
    description = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "scope_key", "canonical_path"], name="memory_topic_scope_path_unique"
            ),
            models.CheckConstraint(condition=~models.Q(scope_key=""), name="memory_topic_scope_nonempty"),
            models.CheckConstraint(condition=~models.Q(canonical_path=""), name="memory_topic_path_nonempty"),
        ]
        indexes = [models.Index(fields=["user", "scope_key", "parent"], name="memory_topic_children_idx")]

    def clean(self):
        from khoj.processor.memory.normalization import normalize_topic_name

        super().clean()
        cached_agent = self._state.fields_cache.get("agent")
        if cached_agent is not None and cached_agent.pk is None:
            raise ValidationError("A persisted agent is required")
        try:
            self.name, self.normalized_name = normalize_topic_name(self.name)
            self.scope_key, agent = memory_agent_scope(self.agent_id)
            self.agent = agent
        except (ValueError, Agent.DoesNotExist) as error:
            raise ValidationError(str(error)) from error
        if (
            agent
            and agent.creator_id != self.user_id
            and agent.privacy_level not in (Agent.PrivacyLevel.PUBLIC, Agent.PrivacyLevel.PROTECTED)
        ):
            raise ValidationError("Agent is not accessible to this user")
        if not isinstance(self.aliases, list) or any(not isinstance(a, str) or not a.strip() for a in self.aliases):
            raise ValidationError("Aliases must be an array of nonempty strings")
        depth = 1
        visited = {self.pk} if self.pk else set()
        parent = MemoryTopic.objects.get(pk=self.parent_id) if self.parent_id else None
        current = parent
        while current is not None:
            if current.pk in visited:
                raise ValidationError("Topic parent cycle")
            visited.add(current.pk)
            if (
                current.user_id != self.user_id
                or current.scope_key != self.scope_key
                or current.agent_id != self.agent_id
            ):
                raise ValidationError("Topic parent belongs to a different user/agent scope")
            depth += 1
            if depth > 3:
                raise ValidationError("Topic hierarchy supports at most three levels")
            current = MemoryTopic.objects.get(pk=current.parent_id) if current.parent_id else None
        self.canonical_path = f"{parent.canonical_path}/{self.normalized_name}" if parent else self.normalized_name
        if self.pk:
            original = (
                MemoryTopic.objects.filter(pk=self.pk)
                .values("user_id", "agent_id", "parent_id", "normalized_name", "canonical_path", "scope_key")
                .first()
            )
            if original and any(getattr(self, key) != value for key, value in original.items()):
                raise ValidationError("Topic hierarchy/ownership is immutable; create a new topic instead")

    def save(self, *args, **kwargs):
        self.full_clean(validate_unique=False, validate_constraints=False)
        super().save(*args, **kwargs)


class MemoryTopicLink(DbBaseModel):
    class TagSource(models.TextChoices):
        EXPLICIT = "explicit"
        BACKFILL = "backfill"

    memory = models.ForeignKey(UserMemory, on_delete=models.CASCADE, related_name="topic_links")
    topic = models.ForeignKey(MemoryTopic, on_delete=models.CASCADE, related_name="memory_links")
    tag_source = models.CharField(max_length=20, choices=TagSource.choices, default=TagSource.EXPLICIT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["memory", "topic"], name="memory_topic_link_unique")]

    def clean(self):
        super().clean()
        memory = UserMemory.objects.get(pk=self.memory_id)
        topic = MemoryTopic.objects.get(pk=self.topic_id)
        scope, agent = memory_agent_scope(memory.agent_id)
        if (
            memory.user_id != topic.user_id
            or scope != topic.scope_key
            or topic.agent_id != (agent.pk if agent else None)
        ):
            raise ValidationError("Memory/topic must belong to the same user and exact agent scope")
        if self.pk:
            original = MemoryTopicLink.objects.filter(pk=self.pk).values("memory_id", "topic_id").first()
            if original and any(getattr(self, key) != value for key, value in original.items()):
                raise ValidationError("Link endpoints are immutable")

    def save(self, *args, **kwargs):
        self.full_clean(validate_unique=False, validate_constraints=False)
        super().save(*args, **kwargs)


class MemoryWriteEvent(DbBaseModel):
    """Transactional outbox. Stable turn identity, bounded retries and lease fencing."""

    user = models.ForeignKey(KhojUser, on_delete=models.CASCADE)
    agent = models.ForeignKey(Agent, null=True, blank=True, on_delete=models.SET_NULL)
    scope_key = models.CharField(max_length=80)
    conversation = models.ForeignKey("Conversation", on_delete=models.CASCADE)
    turn_id = models.CharField(max_length=200)
    event_type = models.CharField(max_length=32, default="extract_facts")
    source_digest = models.CharField(max_length=64)
    status = models.CharField(
        max_length=16,
        default="pending",
        choices=[(s, s) for s in ("pending", "processing", "succeeded", "retryable", "failed", "skipped")],
    )
    attempt_count = models.PositiveIntegerField(default=0)
    next_retry_at = models.DateTimeField(default=timezone.now)
    lease_token = models.UUIDField(null=True, blank=True)
    lease_until = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=64, blank=True, default="")
    proposals = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "conversation", "turn_id", "event_type"], name="memory_write_event_turn_unique"
            )
        ]
        indexes = [models.Index(fields=["status", "next_retry_at"], name="memory_write_event_due_idx")]
