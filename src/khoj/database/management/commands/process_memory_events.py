"""Run one bounded durable-outbox recovery batch; safe to invoke repeatedly."""

from asgiref.sync import async_to_sync
from django.core.management.base import BaseCommand

from khoj.processor.memory.write_events import process_pending_events


class Command(BaseCommand):
    help = "Process pending or expired-lease memory write events (uses configured model)"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=10)

    def handle(self, *args, **options):
        from khoj.configure import initialize_server

        initialize_server()
        count = async_to_sync(process_pending_events)(limit=options["limit"])
        self.stdout.write(f"Processed {count} memory events")
