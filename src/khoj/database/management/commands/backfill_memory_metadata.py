"""Safe, resumable metadata backfill without embeddings or semantic inference."""

import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from khoj.database.adapters import ConversationAdapters
from khoj.database.adapters.memory import TOPIC_INDEX_VERSION, memory_content_hash
from khoj.database.models import UserMemory


class Command(BaseCommand):
    help = "Backfill missing SHA256 hashes and existing topic-link index version; defaults to read-only dry-run."

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true")
        mode.add_argument("--apply", action="store_true")
        parser.add_argument("--batch-size", type=int, default=100)
        parser.add_argument("--limit", type=int)
        parser.add_argument("--user-id", type=int)
        parser.add_argument("--resume-after-id", type=int, default=0)

    def handle(self, *args, **options):
        size, limit, resume = options["batch_size"], options["limit"], options["resume_after_id"]
        if size <= 0 or (limit is not None and limit < 0) or resume < 0:
            raise CommandError("batch-size must be positive; limit and resume-after-id must be nonnegative")
        apply = options["apply"]
        queryset = UserMemory.objects.filter(pk__gt=resume)
        if options["user_id"] is not None:
            queryset = queryset.filter(user_id=options["user_id"])
        total = queryset.count()
        stats = {
            "mode": "apply" if apply else "dry-run",
            "total": total,
            "unclassified": queryset.filter(memory_type=UserMemory.MemoryType.UNCLASSIFIED).count(),
            "without_topics": queryset.filter(topic_links__isnull=True).count(),
            "estimated": min(total, limit) if limit is not None else total,
            "scanned": 0,
            "batches": 0,
            "would_update": 0,
            "updated": 0,
            "pending_topics": 0,
            "errors": 0,
            "failed_ids": [],
            "last_id": resume,
            "skipped": {"memory_disabled": 0, "already_current": 0, "deleted": 0},
        }
        remaining = stats["estimated"]
        while remaining > 0:
            ids = list(
                queryset.filter(pk__gt=stats["last_id"])
                .order_by("pk")
                .values_list("pk", flat=True)[: min(size, remaining)]
            )
            if not ids:
                break
            stats["batches"] += 1
            for memory_id in ids:
                stats["scanned"] += 1
                stats["last_id"] = memory_id
                remaining -= 1
                try:
                    # One transaction/savepoint per row: a bad record does not
                    # roll back successful metadata updates in the same batch.
                    with transaction.atomic():
                        rows = UserMemory.objects.select_for_update() if apply else UserMemory.objects
                        memory = rows.select_related("user").filter(pk=memory_id).first()
                        if memory is None:
                            stats["skipped"]["deleted"] += 1
                            continue
                        if not ConversationAdapters.is_memory_enabled(memory.user):
                            stats["skipped"]["memory_disabled"] += 1
                            continue
                        links = list(memory.topic_links.select_related("topic"))
                        for link in links:
                            link.clean()  # Recheck existing user/agent ownership.
                        changes = {}
                        if not memory.content_hash:
                            changes["content_hash"] = memory_content_hash(memory.raw)
                        if links and memory.index_version == 0:
                            changes["index_version"] = TOPIC_INDEX_VERSION
                        if not links:
                            stats["pending_topics"] += 1
                        if changes:
                            stats["would_update"] += 1
                            if apply:
                                # Do not save(): auto_now would change legacy
                                # recent-memory eligibility. Raw/vector untouched.
                                UserMemory.objects.filter(pk=memory.pk).update(**changes)
                                stats["updated"] += 1
                        else:
                            stats["skipped"]["already_current"] += 1
                except Exception as error:
                    stats["errors"] += 1
                    stats["failed_ids"].append(memory_id)
                    # Exception messages can contain user content; only log type.
                    self.stderr.write(f"memory_id={memory_id} error_type={type(error).__name__}")
        self.stdout.write(json.dumps(stats, sort_keys=True))
