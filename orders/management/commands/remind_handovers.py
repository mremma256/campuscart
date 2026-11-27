"""Remind sellers and buyers about hand-overs that are taking too long."""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from notifications.models import Notification
from orders.models import Order

PREFIX = "Reminder:"


class Command(BaseCommand):
    help = "Nudge sellers with paid orders, and buyers with orders ready for hand-over, after HANDOVER_REMINDER_DAYS."

    def handle(self, *args, **options):
        days = settings.HANDOVER_REMINDER_DAYS
        cutoff = timezone.now() - timedelta(days=days)
        sent = 0
        for order in Order.objects.filter(status=Order.Status.PAID, paid_at__lt=cutoff).select_related("seller"):
            sent += self.remind(order, order.seller,
                                f"{PREFIX} {order.reference} was paid {days}+ days ago. Mark it ready and meet the "
                                f"buyer at {order.safe_zone}, or refund them if you can't sell it.")
        for order in Order.objects.filter(status=Order.Status.READY, ready_at__lt=cutoff).select_related("buyer"):
            sent += self.remind(order, order.buyer,
                                f"{PREFIX} {order.reference} has been ready for {days}+ days. Meet the seller at "
                                f"{order.safe_zone} and approve the item, or raise a dispute if something is wrong.")
        self.stdout.write(f"Sent {sent} reminder{'s' if sent != 1 else ''}.")

    def remind(self, order, user, message):
        """At most one reminder per order per day."""
        recent = timezone.now() - timedelta(days=1)
        if Notification.objects.filter(order=order, user=user, message__startswith=PREFIX, created_at__gte=recent).exists():
            return 0
        Notification.objects.create(user=user, order=order, message=message)
        return 1
