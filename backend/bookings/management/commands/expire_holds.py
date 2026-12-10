import time
from argparse import ArgumentParser
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from bookings.services import expire_stale_holds


class Command(BaseCommand):
    help = "Expire stale reservation holds and revoke their access codes."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--loop",
            type=int,
            metavar="N",
            help="Repeat every N seconds.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        loop_seconds = options["loop"]
        if loop_seconds is not None and loop_seconds <= 0:
            raise CommandError("--loop must be a positive number of seconds.")

        while True:
            expired_count = expire_stale_holds()
            self.stdout.write(f"Expired {expired_count} stale holds.")
            if loop_seconds is None:
                return
            time.sleep(loop_seconds)
