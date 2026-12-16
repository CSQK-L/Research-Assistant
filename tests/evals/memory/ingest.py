"""Idempotent retrieval-only corpus preparation in a dedicated test database."""

from dataclasses import asdict
from pathlib import Path

from .datasets import digest


MARKER = "memory-eval-v1"


def assert_eval_database(name):
    if not isinstance(name, str) or not name.startswith("test_memory_eval_") or name == "test_memory_eval_":
        raise ValueError("Use a dedicated migrated PostgreSQL database named test_memory_eval_<name>; refusing writes")


def corpus_identity(request, embedding_fingerprint=None):
    # Independent of query, answers, variant, sampling order and Python hash seed.
    key = digest(
        {
            "user_id": request.user_id,
            "history": [asdict(t) for t in request.history],
            "embedding_fingerprint": embedding_fingerprint,
        }
    )
    return f"memory-eval-{key[:40]}"


async def ingest_history(request, store):
    """Only a history-only RetrievalRequest may be passed to the database store."""
    if not request.history:
        raise ValueError("Cannot ingest an empty history")
    return await store.prepare(corpus_identity(request, getattr(store, "embedding_fingerprint", None)), request.history)


class DjangoEvalStore:
    def __init__(self, expected_database, embedding_fingerprint=None):
        from django.db import connection

        assert_eval_database(expected_database)
        if connection.settings_dict["NAME"] != expected_database or connection.vendor != "postgresql":
            raise ValueError("Connected database does not match the explicit isolated PostgreSQL database")
        self.expected_database = expected_database
        self.embedding_fingerprint = embedding_fingerprint

    async def prepare(self, identity, history):
        from asgiref.sync import sync_to_async

        return await sync_to_async(self._prepare, thread_sensitive=True)(identity, history)

    def _prepare(self, identity, history):
        from asgiref.sync import async_to_sync
        from django.db import connection, transaction
        from django.utils import timezone

        from khoj.database.adapters import UserMemoryAdapters, get_default_search_model
        from khoj.database.models import KhojUser, UserMemory

        assert_eval_database(connection.settings_dict["NAME"])
        if not self.embedding_fingerprint:
            raise ValueError("Embedding fingerprint required before preparing evaluation memories")
        if connection.settings_dict["NAME"] != self.expected_database:
            raise ValueError("Database changed during evaluation")
        raw_to_source = {turn.memory_text(): turn.source_id for turn in history}
        if len(raw_to_source) != len(history) or len({t.source_id for t in history}) != len(history):
            raise ValueError("History source IDs must be unique")
        model = get_default_search_model()
        # Entire preparation is atomic; lock the deterministic user before checking
        # existing rows, including concurrent preparations of the same corpus.
        with transaction.atomic():
            user, created = KhojUser.objects.get_or_create(
                username=identity,
                defaults={
                    "email": f"{identity}@memory-eval.invalid",
                    "first_name": MARKER,
                    "is_active": False,
                    "password": "!memory-eval-disabled",
                },
            )
            user = KhojUser.objects.select_for_update().get(pk=user.pk)
            if (
                user.email != f"{identity}@memory-eval.invalid"
                or user.first_name != MARKER
                or user.is_active
                or user.has_usable_password()
            ):
                raise ValueError("Evaluation user identity collision; refusing access")
            existing = list(UserMemory.objects.filter(user=user).order_by("created_at", "id"))
            raw_seen = set()
            for memory in existing:
                if (
                    memory.raw not in raw_to_source
                    or memory.agent_id is not None
                    or memory.search_model_id != model.pk
                    or memory.raw in raw_seen
                ):
                    raise ValueError(
                        "Foreign, duplicate or incompatible memory in evaluation scope; use a fresh test DB"
                    )
                raw_seen.add(memory.raw)

            async def save_raw(raw):
                # The current adapter decorator is synchronous but returns a
                # coroutine. Wrap it so asgiref recognizes the async boundary.
                return await UserMemoryAdapters.save_memory(user=user, memory=raw)

            for turn in history:
                raw = turn.memory_text()
                if raw not in raw_seen:
                    memory = async_to_sync(save_raw)(raw)
                    existing.append(memory)
            # Pin recent-memory eligibility on every preparation; do not rewrite
            # content or created_at. All corpus turns are equally recent, as when
            # originally imported; historical timestamps remain in raw text.
            UserMemory.objects.filter(user=user).update(updated_at=timezone.now())
            mapping = {m.id: raw_to_source[m.raw] for m in existing}
        return user, mapping


def initialize_django(expected_database, embedding_path):
    """No migrations, default-user creation, server startup, network or downloads."""
    import os

    assert_eval_database(expected_database)
    # Khoj settings can start embedded Postgres on import. Reject it before
    # django.setup(), so the database guard cannot itself start another DB.
    if os.getenv("USE_EMBEDDED_DB", "").strip().lower() in {"true", "1", "yes", "on"}:
        raise ValueError("USE_EMBEDDED_DB must be disabled for isolated evaluation")
    if not embedding_path or not Path(embedding_path).is_dir():
        raise ValueError("--embedding-path must be an existing local SentenceTransformer model directory")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "khoj.app.settings")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import django

    django.setup()
    store = DjangoEvalStore(expected_database)
    from khoj.database.adapters import get_default_search_model
    from khoj.database.models import SearchModelConfig
    from khoj.processor.embeddings import EmbeddingsModel
    from khoj.utils import state
    from khoj.utils.helpers import fix_json_dict

    model = get_default_search_model()
    if (
        model.embeddings_inference_endpoint
        or model.embeddings_inference_endpoint_type != SearchModelConfig.ApiType.LOCAL
    ):
        raise ValueError("Evaluation CLI only enables local embeddings; remote embedding calls are disabled")
    local_path = str(Path(embedding_path).resolve())
    state.embeddings_model = {
        model.name: EmbeddingsModel(
            model_name=local_path,
            query_encode_kwargs=model.bi_encoder_query_encode_config,
            docs_encode_kwargs=model.bi_encoder_docs_encode_config,
            model_kwargs={**fix_json_dict(model.bi_encoder_model_config or {}), "local_files_only": True},
        )
    }
    # Directory name alone does not identify weights. Hash local model files for
    # paired-run validation, streaming instead of reading weights into memory.
    import hashlib

    checksum = hashlib.sha256()
    for file in sorted(Path(local_path).rglob("*")):
        if file.is_file():
            checksum.update(str(file.relative_to(local_path)).encode())
            with file.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    checksum.update(chunk)
    info = {
        "name": model.name,
        "model": model.bi_encoder,
        "weights_sha256": checksum.hexdigest(),
        "threshold": model.bi_encoder_confidence_threshold,
        "model_kwargs": model.bi_encoder_model_config,
        "query_encode_kwargs": model.bi_encoder_query_encode_config,
        "docs_encode_kwargs": model.bi_encoder_docs_encode_config,
    }
    store.embedding_fingerprint = digest(info)
    return store, info
