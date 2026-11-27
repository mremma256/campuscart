"""Pages for CampusCart administrators: the dispute queue and the transaction ledger."""

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Exists, OuterRef, Q, Sum
from django.views.generic import ListView

from orders.models import Order
from payments.models import Payment

S = Order.Status


class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_staff


class DisputeQueueView(StaffRequiredMixin, ListView):
    """Orders waiting for an administrator: disputes, and payouts or refunds that failed."""

    template_name = "core/manage/disputes.html"
    context_object_name = "disputes"

    def get_queryset(self):
        return (Order.objects.filter(status=S.DISPUTED).select_related("buyer", "seller", "safe_zone")
                .order_by("updated_at"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        released = Payment.objects.filter(order=OuterRef("pk"), kind__in=["PAYOUT", "REFUND"], status="SUCCESSFUL")
        context["stuck"] = (Order.objects.filter(status__in=[S.APPROVED, S.REFUNDED])
                            .annotate(done=Exists(released)).filter(done=False)
                            .select_related("buyer", "seller"))
        return context


class LedgerView(StaffRequiredMixin, ListView):
    """Every mobile money movement on CampusCart, with totals."""

    template_name = "core/manage/ledger.html"
    context_object_name = "payments"
    paginate_by = 50

    def get_queryset(self):
        qs = Payment.objects.select_related("order")
        self.kind = self.request.GET.get("kind", "")
        self.status = self.request.GET.get("status", "")
        self.q = self.request.GET.get("q", "").strip()
        if self.kind in Payment.Kind.values:
            qs = qs.filter(kind=self.kind)
        if self.status in Payment.Status.values:
            qs = qs.filter(status=self.status)
        if self.q:
            qs = qs.filter(Q(order__reference__icontains=self.q) | Q(phone__icontains=self.q)
                           | Q(provider_reference__icontains=self.q))
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        ok = Payment.objects.filter(status=Payment.Status.SUCCESSFUL)
        total = lambda kind: ok.filter(kind=kind).aggregate(t=Sum("amount"))["t"] or 0  # noqa: E731
        collected, paid_out, refunded = total("COLLECTION"), total("PAYOUT"), total("REFUND")
        context.update({
            "totals": {"collected": collected, "paid_out": paid_out, "refunded": refunded,
                       "held": collected - paid_out - refunded},
            "kinds": Payment.Kind.choices, "statuses": Payment.Status.choices,
            "kind": self.kind, "status": self.status, "q": self.q,
            "querystring": "&".join(f"{k}={v}" for k, v in [("kind", self.kind), ("status", self.status), ("q", self.q)] if v),
        })
        return context
