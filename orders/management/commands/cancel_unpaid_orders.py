"""Cancel orders that were never paid, so their stock goes back on sale."""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from orders import workflow
from orders.models import Order
from payments.models import Payment
from payments.services import refresh_due


class Command(BaseCommand):
    help = "Cancel orders still awaiting payment after UNPAID_ORDER_HOURS (default 24)."

    def handle(self, *args, **options):
        refresh_due()  # Expired payment prompts first, so their orders can be cancelled.
        hours = settings.UNPAID_ORDER_HOURS
        cutoff = timezone.now() - timedelta(hours=hours)
        stale = (Order.objects.filter(status=Order.Status.PLACED, created_at__lt=cutoff)
                 .exclude(payments__status=Payment.Status.PENDING))
        count = 0
        for order in stale:
            workflow.move(order, Order.Status.CANCELLED,
                          reason=f"Not paid within {hours} hours, so the item went back on sale.")
            count += 1
        self.stdout.write(f"Cancelled {count} unpaid order{'s' if count != 1 else ''}.")
