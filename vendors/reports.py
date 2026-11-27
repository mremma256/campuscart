"""Numbers for a vendor's dashboard and sales reconciliation."""

from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from catalog.models import Listing
from orders.models import Order
from payments.models import Payment

S = Order.Status


def _sum(qs, field="amount"):
    return qs.aggregate(total=Sum(field))["total"] or 0


def dashboard_stats(seller):
    orders = Order.objects.filter(seller=seller)
    listings = Listing.objects.filter(seller=seller)
    payouts = Payment.objects.filter(order__seller=seller, kind=Payment.Kind.PAYOUT, status=Payment.Status.SUCCESSFUL)
    week_ago = timezone.now() - timedelta(days=7)
    live = listings.filter(status=Listing.Status.ACTIVE, quantity__gt=0)
    return {
        "items_in_stock": _sum(live, "quantity"),
        "live_listings": live.count(),
        "sold_out": listings.filter(quantity=0).count(),
        "needs_action": orders.filter(status=S.PAID).count(),
        "in_handover": orders.filter(status=S.READY).count(),
        "disputed": orders.filter(status=S.DISPUTED).count(),
        "in_escrow": _sum(orders.filter(status__in=Order.ESCROW_STATUSES)),
        "sales_week": _sum(payouts.filter(completed_at__gte=week_ago)),
        "orders_week": payouts.filter(completed_at__gte=week_ago).count(),
        "paid_out_total": _sum(payouts),
    }


def pipeline(seller):
    """Number of orders at each stage, in workflow order."""
    counts = dict(Order.objects.filter(seller=seller).values_list("status").annotate(n=Count("id")))
    return [{"status": value, "label": label, "count": counts.get(value, 0)} for value, label in S.choices]


def daily_sales(seller, days=14):
    """Payouts received per day for the last ``days`` days, oldest first (for the chart)."""
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    rows = (Payment.objects.filter(order__seller=seller, kind=Payment.Kind.PAYOUT, status=Payment.Status.SUCCESSFUL,
                                   completed_at__date__gte=start)
            .annotate(day=TruncDate("completed_at")).values("day").annotate(total=Sum("amount")))
    by_day = {row["day"]: row["total"] for row in rows}
    return [{"day": start + timedelta(days=i), "total": by_day.get(start + timedelta(days=i), 0)} for i in range(days)]


def low_stock(seller):
    return Listing.objects.filter(seller=seller, status=Listing.Status.ACTIVE, quantity__lte=1).order_by("quantity")


def ledger(seller, start=None, end=None):
    """Every payment on the seller's orders in a date range (inclusive), newest first."""
    qs = Payment.objects.filter(order__seller=seller).select_related("order")
    if start:
        qs = qs.filter(created_at__date__gte=start)
    if end:
        qs = qs.filter(created_at__date__lte=end)
    return qs


def reconciliation_summary(payments):
    ok = payments.filter(status=Payment.Status.SUCCESSFUL)
    collected = _sum(ok.filter(kind=Payment.Kind.COLLECTION))
    paid_out = _sum(ok.filter(kind=Payment.Kind.PAYOUT))
    refunded = _sum(ok.filter(kind=Payment.Kind.REFUND))
    return {
        "collected": collected,
        "paid_out": paid_out,
        "refunded": refunded,
        "difference": collected - paid_out - refunded,
        "failed": payments.filter(status=Payment.Status.FAILED).count(),
        "pending": payments.filter(status=Payment.Status.PENDING).count(),
    }
