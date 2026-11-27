"""Place orders, see them, and move them through the workflow."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, ListView

from accounts.mixins import VendorRequiredMixin, VerifiedRequiredMixin
from catalog.models import Listing

from . import workflow
from .forms import OrderForm, ReviewForm
from .models import Order, Review
from .services import place_order

S = Order.Status


def visible_orders(user):
    """Orders a user may open: their purchases and sales, or every order for staff."""
    qs = Order.objects.select_related("buyer", "seller", "listing", "listing__category", "safe_zone")
    if user.is_staff:
        return qs
    return qs.filter(Q(buyer=user) | Q(seller=user))


class PlaceOrderView(VerifiedRequiredMixin, View):
    """The "Buy now" form on a listing page."""

    def post(self, request, pk):
        listing = get_object_or_404(Listing, pk=pk)
        form = OrderForm(request.POST, listing=listing)
        if not form.is_valid():
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, error)
            return redirect(listing)
        try:
            order = place_order(request.user, listing, form.cleaned_data["quantity"],
                                form.cleaned_data["safe_zone"], form.cleaned_data["note"])
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return redirect(listing)
        messages.success(request, f"Order {order.reference} placed. Pay now to secure the item.")
        return redirect(order)


class OrderDetailView(VerifiedRequiredMixin, DetailView):
    template_name = "orders/order_detail.html"
    context_object_name = "order"
    slug_field = slug_url_kwarg = "reference"

    def get_queryset(self):
        return visible_orders(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order, user = self.object, self.request.user
        context["is_buyer"] = user.pk == order.buyer_id
        context["is_seller"] = user.pk == order.seller_id
        context["targets"] = workflow.allowed_targets(order, user)
        context["events"] = order.events.select_related("actor")
        context["steps"] = progress_steps(order)
        context["payments"] = order.payments.all()
        pending = order.payments.filter(status="PENDING").first()
        context["pending_payment"] = pending
        if pending:
            from django.urls import reverse
            context["pending_status_url"] = reverse("payments:status_json", args=[pending.reference])
        context["review"] = Review.objects.filter(order=order).first()
        context["can_review"] = (user.pk == order.buyer_id and order.status == S.COMPLETED
                                 and context["review"] is None)
        if context["can_review"]:
            context["review_form"] = ReviewForm()
        last_release = order.payments.filter(kind__in=["PAYOUT", "REFUND"]).first()
        context["release_failed"] = (order.status in (S.APPROVED, S.REFUNDED)
                                     and (last_release is None or last_release.status == "FAILED"))
        return context


def progress_steps(order):
    """The five stages of a normal order, marked done, current or to come."""
    stages = [(S.PLACED, "Placed"), (S.PAID, "Paid"), (S.READY, "Hand-over"),
              (S.APPROVED, "Approved"), (S.COMPLETED, "Completed")]
    order_of = [s for s, _ in stages]
    reached = order.status
    if reached == S.DISPUTED:
        reached = S.READY if order.ready_at else S.PAID
    if reached in (S.CANCELLED, S.REFUNDED):
        reached = S.PAID if order.paid_at else S.PLACED
    index = order_of.index(reached)
    return [{"label": label, "state": "done" if i < index or reached == S.COMPLETED else
             ("current" if i == index else "todo")} for i, (_, label) in enumerate(stages)]


class PurchasesView(VerifiedRequiredMixin, ListView):
    template_name = "orders/purchases.html"
    context_object_name = "orders"
    paginate_by = 20

    def get_queryset(self):
        return Order.objects.filter(buyer=self.request.user).select_related("seller", "safe_zone", "listing__category")


class SalesView(VendorRequiredMixin, ListView):
    """A vendor's incoming orders, filtered by stage."""

    template_name = "orders/sales.html"
    context_object_name = "orders"
    paginate_by = 20
    TABS = [
        ("action", "Needs action", [S.PAID]),
        ("handover", "Hand-over", [S.READY]),
        ("unpaid", "Awaiting payment", [S.PLACED]),
        ("disputed", "Disputed", [S.DISPUTED]),
        ("done", "Completed", [S.APPROVED, S.COMPLETED]),
        ("closed", "Cancelled and refunded", [S.CANCELLED, S.REFUNDED]),
    ]

    def get_queryset(self):
        self.tab = self.request.GET.get("tab", "action")
        statuses = dict((key, sts) for key, _, sts in self.TABS).get(self.tab)
        if statuses is None:
            self.tab, statuses = "action", [S.PAID]
        return (Order.objects.filter(seller=self.request.user, status__in=statuses)
                .select_related("buyer", "safe_zone", "listing__category"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        counts = dict(Order.objects.filter(seller=self.request.user).values_list("status").annotate(n=Count("id")))
        context["tabs"] = [{"key": key, "label": label, "count": sum(counts.get(s, 0) for s in sts)}
                           for key, label, sts in self.TABS]
        context["tab"] = self.tab
        context["querystring"] = f"tab={self.tab}"
        return context


class ReviewView(VerifiedRequiredMixin, View):
    """The buyer rates the seller once the order is completed."""

    def post(self, request, reference):
        order = get_object_or_404(Order, reference=reference, buyer=request.user)
        if order.status != S.COMPLETED or Review.objects.filter(order=order).exists():
            messages.error(request, "You can rate the seller once, after the order is completed.")
            return redirect(order)
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.order, review.seller = order, order.seller
            review.save()
            messages.success(request, "Thanks for rating the seller. It helps other students buy with confidence.")
        else:
            messages.error(request, "Choose a rating from 1 to 5 stars.")
        return redirect(order)


class OrderActionView(VerifiedRequiredMixin, View):
    """Buttons on the order page. Each action is one workflow change, plus any money movement."""

    def post(self, request, reference, action):
        from payments import services as pay

        order = get_object_or_404(visible_orders(request.user), reference=reference)
        user, reason = request.user, request.POST.get("reason", "")
        actions = {
            "cancel": (lambda: workflow.move(order, S.CANCELLED, user=user, reason=reason),
                       "Order cancelled. The item is back on sale."),
            "ready": (lambda: workflow.move(order, S.READY, user=user),
                      "Marked ready for hand-over. The buyer will meet you at the safe zone."),
            "approve": (lambda: pay.approve_order(order, user),
                        "Thank you! You approved the item, and the money is on its way to the seller."),
            "dispute": (lambda: workflow.move(order, S.DISPUTED, user=user, reason=reason),
                        "Dispute raised. Your money stays in escrow while an administrator reviews it."),
            "refund": (lambda: pay.refund_order(order, user, reason),
                       "The order is refunded and the buyer is getting their money back."),
            "dismiss": (lambda: pay.dismiss_dispute(order, user, reason),
                        "Dispute dismissed. The money is being released to the seller."),
            "retry": (lambda: pay.retry_release(order) if user.is_staff else self.forbid(),
                      "Payment sent again."),
        }
        if action not in actions:
            raise Http404
        run, done_message = actions[action]
        try:
            payment = run()
        except (workflow.TransitionError, PermissionDenied, pay.PaymentError) as exc:
            messages.error(request, str(exc))
            return redirect(order)
        if getattr(payment, "status", None) == "FAILED":
            messages.warning(request, f"The order was updated, but the mobile money transfer failed: "
                                      f"{payment.failure_reason} An administrator will retry it.")
        else:
            messages.success(request, done_message)
        return redirect(order)

    @staticmethod
    def forbid():
        raise PermissionDenied("Only administrators can retry payments.")
