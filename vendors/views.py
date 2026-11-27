"""The vendor dashboard, sales reconciliation and CSV export."""

import csv
from datetime import date, timedelta

from django.http import HttpResponse
from django.utils import timezone
from django.views.generic import TemplateView, View

from accounts.mixins import VendorRequiredMixin
from accounts.validators import local_phone

from . import reports


class DashboardView(VendorRequiredMixin, TemplateView):
    template_name = "vendors/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        seller = self.request.user
        sales = reports.daily_sales(seller)
        context.update({
            "stats": reports.dashboard_stats(seller),
            "pipeline": reports.pipeline(seller),
            "low_stock": reports.low_stock(seller)[:6],
            "chart_labels": [f"{d['day'].day} {d['day']:%b}" for d in sales],
            "chart_values": [d["total"] for d in sales],
            "recent_orders": seller.sales.select_related("buyer", "safe_zone")[:5],
        })
        return context


def parse_range(request):
    """Read ?start=YYYY-MM-DD&end=YYYY-MM-DD, defaulting to the last 30 days."""
    today = timezone.localdate()
    try:
        end = date.fromisoformat(request.GET.get("end", ""))
    except ValueError:
        end = today
    try:
        start = date.fromisoformat(request.GET.get("start", ""))
    except ValueError:
        start = end - timedelta(days=29)
    if start > end:
        start, end = end, start
    return start, end


class ReconciliationView(VendorRequiredMixin, TemplateView):
    """Match every mobile money movement to its order, for a date range."""

    template_name = "vendors/reconciliation.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        start, end = parse_range(self.request)
        payments = reports.ledger(self.request.user, start, end)
        context.update({
            "start": start, "end": end, "payments": payments[:500],
            "summary": reports.reconciliation_summary(payments),
            "payouts": payments.filter(kind="PAYOUT"),
        })
        return context


class ReconciliationCsvView(VendorRequiredMixin, View):
    def get(self, request):
        start, end = parse_range(request)
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="campuscart-sales-{start}-to-{end}.csv"'
        writer = csv.writer(response)
        writer.writerow(["Date", "Order", "Item", "Type", "Network", "Phone", "Amount (UGX)", "Status",
                         "Provider reference", "Order status"])
        for p in reports.ledger(request.user, start, end):
            writer.writerow([
                timezone.localtime(p.created_at).strftime("%Y-%m-%d %H:%M"), p.order.reference, p.order.title,
                p.get_kind_display(), p.network_short, local_phone(p.phone), p.amount, p.status_label,
                p.provider_reference, p.order.get_status_display(),
            ])
        return response
