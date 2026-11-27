"""Settle simulated mobile money payments whose waiting time is over."""

from django.core.management.base import BaseCommand

from payments.services import refresh_due


class Command(BaseCommand):
    help = "Finish pending simulated payments (expired prompts, completed processing)."

    def handle(self, *args, **options):
        total = 0
        while (settled := refresh_due()):
            total += settled
        self.stdout.write(f"Settled {total} payment{'s' if total != 1 else ''}.")
