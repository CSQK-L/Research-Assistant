"""Explicit, non-destructive UserMemory index administration for pg_search 0.26."""

import re

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connections, transaction
from django.utils.connection import ConnectionDoesNotExist

from khoj.database.management.commands.setup_bm25_index import (
    Environment,
    IndexInfo,
    quote_identifier,
)
from khoj.database.management.commands.setup_bm25_index import (
    prerequisites as database_prerequisites,
)
from khoj.database.models import UserMemory

INDEX_NAME = "khoj_user_memory_bm25_v1"
INDEX_FIELDS = ("raw", "user", "agent", "status", "memory_type", "valid_from", "valid_to", "expires_at")


def index_expressions():
    return (UserMemory._meta.pk.column, *(UserMemory._meta.get_field(f).column for f in INDEX_FIELDS))


def create_index_sql(schema, table):
    columns = list(map(quote_identifier, index_expressions()))
    columns[1] = f'({columns[1]}::"pdb"."icu")'
    return f"CREATE INDEX {quote_identifier(INDEX_NAME)} ON {quote_identifier(schema)}.{quote_identifier(table)} USING paradedb ({', '.join(columns)})"


def inspect_database(connection):
    """Read catalogs for UserMemory only; shared catalog types/compatibility policy."""
    if connection.vendor != "postgresql":
        raise CommandError("Memory BM25 requires PostgreSQL")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT current_database(), current_user, current_setting('server_version'), current_setting('server_version_num')::int, (SELECT setting FROM pg_settings WHERE name='shared_preload_libraries'), current_schema()"
        )
        database, user, version, version_num, preload, default_schema = cursor.fetchone()
        cursor.execute("SELECT extname, extversion FROM pg_extension WHERE extname IN ('vector','pg_search')")
        extensions = dict(cursor.fetchall())
        cursor.execute("SELECT name, default_version FROM pg_available_extensions WHERE name IN ('vector','pg_search')")
        available = dict(cursor.fetchall())
        cursor.execute(
            "SELECT c.oid,n.nspname,c.relname,c.relkind, pg_has_role(c.relowner,'USAGE') AND has_schema_privilege(n.oid,'CREATE') AND has_schema_privilege(n.oid,'USAGE') FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.oid=to_regclass(%s)",
            [quote_identifier(UserMemory._meta.db_table)],
        )
        oid, schema, table, kind, can_create = cursor.fetchone() or (
            None,
            default_schema or "public",
            UserMemory._meta.db_table,
            None,
            False,
        )
        if oid is not None:
            cursor.execute(
                "SELECT attname FROM pg_attribute WHERE attrelid=%s AND attnum>0 AND NOT attisdropped",
                [oid],
            )
            missing = set(index_expressions()) - {row[0] for row in cursor.fetchall()}
            if missing:
                raise CommandError("UserMemory missing required index columns: " + ", ".join(sorted(missing)))
        cursor.execute(
            "SELECT EXISTS(SELECT 1 FROM pg_am WHERE amname='paradedb'), to_regtype('pdb.icu') IS NOT NULL, CASE WHEN to_regtype('pdb.icu') IS NOT NULL THEN format_type(to_regtype('pdb.icu'),NULL) ELSE 'pdb.icu' END"
        )
        method, icu, icu_name = cursor.fetchone()
        cursor.execute(
            "SELECT c.relname,i.indrelid,am.amname,i.indisvalid,i.indisready,i.indislive, ARRAY(SELECT pg_get_indexdef(c.oid,k,false) FROM generate_series(1,i.indnatts) k), pg_get_expr(i.indpred,i.indrelid),c.reloptions,i.indisunique, CASE WHEN i.indexrelid IS NOT NULL THEN pg_get_indexdef(c.oid) END FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_index i ON i.indexrelid=c.oid LEFT JOIN pg_am am ON am.oid=c.relam WHERE i.indrelid=%s OR (n.nspname=%s AND c.relname=%s) ORDER BY c.relname",
            [oid, schema, INDEX_NAME],
        )
        indexes = tuple(
            IndexInfo(
                r[0],
                r[1],
                r[2],
                bool(r[3]),
                bool(r[4]),
                bool(r[5]),
                tuple(r[6]),
                r[7],
                tuple(r[8] or ()),
                bool(r[9]),
                r[10],
            )
            for r in cursor.fetchall()
        )
    return Environment(
        database,
        user,
        version,
        version_num,
        preload,
        extensions,
        available,
        oid,
        schema,
        table,
        kind,
        bool(can_create),
        method,
        icu,
        indexes,
        icu_name,
    )


def prerequisites(environment):
    return [issue.replace("Entry", "UserMemory") for issue in database_prerequisites(environment)]


def index_status(environment):
    if any(i.name != INDEX_NAME and i.method in ("paradedb", "bm25") for i in environment.indexes):
        return "conflict", "unmanaged ParadeDB index on UserMemory; inspect manually"
    index = next((i for i in environment.indexes if i.name == INDEX_NAME), None)
    if index is None:
        return "missing", "no managed Memory BM25 index"
    if index.table_oid != environment.table_oid or index.method != "paradedb":
        return "conflict", "same-name object targets another table or access method"
    if not (index.valid and index.ready and index.live):
        return "invalid", "index is not valid, ready and live"

    def normalize(expression):
        tokens = re.findall(r'"(?:[^"]|"")*"|::|[A-Za-z_][A-Za-z0-9_]*|\S', expression)
        return tuple(
            token[1:-1] if re.fullmatch(r'"[a-z_][a-z0-9_]*"', token) else token
            for token in tokens
            if token not in ("(", ")")
        )

    expected = list(index_expressions())
    expected[1] += f"::{environment.icu_type_name}"
    if (
        tuple(map(normalize, index.expressions)) != tuple(map(normalize, expected))
        or index.predicate is not None
        or index.options
        or index.unique
    ):
        return "conflict", "index definition differs from Memory v1"
    return "ready", "valid managed Memory BM25 index"


class Command(BaseCommand):
    help = "Inspect (default), preview, or explicitly create the optional UserMemory BM25 index."
    requires_system_checks = []

    def add_arguments(self, parser):
        modes = parser.add_mutually_exclusive_group()
        modes.add_argument("--check", action="store_true")
        modes.add_argument("--dry-run", action="store_true")
        modes.add_argument("--create", action="store_true")
        parser.add_argument("--database", default="default")
        parser.add_argument("--lock-timeout", type=int, default=5)
        parser.add_argument("--statement-timeout", type=int, default=1800)

    def report(self, env):
        status, detail = index_status(env)
        for label, value in (
            ("Database", env.database),
            ("PostgreSQL version", env.server_version),
            ("pg_search version", env.extensions.get("pg_search", "not installed")),
            ("pgvector version", env.extensions.get("vector", "not installed")),
            ("BM25 index name", INDEX_NAME),
            ("BM25 index table", f"{env.schema}.{env.table}"),
            ("BM25 index status", f"{status}: {detail}"),
        ):
            self.stdout.write(f"{label}: {value}")
        for index in env.indexes:
            if index.name == INDEX_NAME:
                self.stdout.write(f"BM25 index definition: {index.definition}")
        for issue in prerequisites(env):
            self.stdout.write(f"Prerequisite: {issue}")

    def handle(self, *args, **options):
        try:
            connection = connections[options["database"]]
            env = inspect_database(connection)
            self.report(env)
            if options["dry_run"]:
                self.stdout.write("Preview only; no database objects changed.")
                self.stdout.write(create_index_sql(env.schema, env.table))
                return
            if not options["create"]:
                return
            for name in ("lock_timeout", "statement_timeout"):
                if type(options[name]) is not int or options[name] <= 0:
                    raise CommandError(f"{name} must be positive seconds")
            status, detail = index_status(env)
            if status in ("conflict", "invalid"):
                raise CommandError(f"Memory BM25 {status}: {detail}; nothing removed")
            issues = prerequisites(env)
            if issues:
                raise CommandError("Cannot create Memory BM25 index: " + "; ".join(issues))
            if status == "ready":
                self.stdout.write("Index already exists with expected definition; no changes.")
                return
            if connection.in_atomic_block or not connection.get_autocommit():
                raise CommandError("Run --create outside caller-managed transactions")
            with transaction.atomic(using=connection.alias):
                with connection.cursor() as cursor:
                    for name in ("lock_timeout", "statement_timeout"):
                        cursor.execute("SELECT set_config(%s,%s,true)", [name, f"{options[name]}s"])
                    cursor.execute(
                        "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0))", [f"khoj:bm25:{env.table_oid}"]
                    )
                    if not cursor.fetchone()[0]:
                        raise CommandError("Another index setup is running")
                    cursor.execute(
                        f"LOCK TABLE {quote_identifier(env.schema)}.{quote_identifier(env.table)} IN SHARE MODE"
                    )
                    current = inspect_database(connection)
                    if current.table_oid != env.table_oid:
                        raise CommandError("UserMemory table identity changed")
                    current_status, detail = index_status(current)
                    if current_status == "missing" and not prerequisites(current):
                        cursor.execute(create_index_sql(current.schema, current.table))
                    elif current_status != "ready":
                        raise CommandError(f"Memory BM25 preflight changed: {detail}")
                    final = inspect_database(connection)
                    if index_status(final)[0] != "ready":
                        raise CommandError("Memory BM25 post-create verification failed; rolled back")
            self.report(final)
            self.stdout.write("Memory BM25 index created and verified.")
        except (DatabaseError, ConnectionDoesNotExist) as error:
            raise CommandError(f"Memory BM25 operation failed ({type(error).__name__})") from error
