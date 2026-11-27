"""Money movements for an order: collect into escrow, pay out to the seller, refund the buyer.

All three are idempotent. A provider result is applied once: repeating a
callback, or approving twice, changes nothing.
"""

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from orders import workflow
from orders.models import Order

from .models import Network, Payment
from .providers import get_provider

logger = logging.getLogger(__name__)
S = Order.Status


class PaymentError(Exception):
    """A payment could not be started."""


def start_collection(order, network, phone):
    """Ask the buyer to pay for an order. Returns the PENDING (or FAILED) payment."""
    if order.status != S.PLACED:
        raise PaymentError("This order is not waiting for payment.")
    if order.payments.filter(kind=Payment.Kind.COLLECTION, status=Payment.Status.PENDING).exists():
        raise PaymentError("A payment for this order is already waiting for approval.")
    if network not in Network.values:
        raise PaymentError("Choose MTN Mobile Money or Airtel Money.")
    provider = get_provider()
    payment = Payment.objects.create(order=order, kind=Payment.Kind.COLLECTION, network=network,
                                     phone=phone, amount=order.amount, provider=provider.name)
    result = provider.request_payment(payment)
    payment.provider_reference = result.provider_reference
    payment.save(update_fields=["provider_reference", "provider_state"])
    if result.status != Payment.Status.PENDING:
        apply_result(payment, result.status, result.failure_reason)
    logger.info("Collection %s started for %s", payment.reference, order.reference)
    return payment


@transaction.atomic
def apply_result(payment, status, failure_reason=""):
    """Record a provider's final answer for a payment and move the order on.

    Safe to call more than once: a payment that is no longer pending is left alone.
    """
    payment = Payment.objects.select_for_update().select_related("order").get(pk=payment.pk)
    if payment.status != Payment.Status.PENDING or status == Payment.Status.PENDING:
        return payment
    payment.status = status
    payment.failure_reason = failure_reason if status == Payment.Status.FAILED else ""
    payment.completed_at = timezone.now()
    try:
        with transaction.atomic():
            payment.save(update_fields=["status", "failure_reason", "completed_at"])
    except IntegrityError:
        # The order was already collected or released by another payment.
        logger.warning("Ignored a duplicate successful %s for %s", payment.kind, payment.order.reference)
        return Payment.objects.get(pk=payment.pk)

    order = payment.order
    if status == Payment.Status.SUCCESSFUL:
        if payment.kind == Payment.Kind.COLLECTION:
            if order.status == S.PLACED:
                workflow.move(order, S.PAID, reason="")
            else:
                # Paid after the order was cancelled: give the money straight back.
                send_refund(order, reason="Payment arrived after the order was cancelled.", payment_only=True)
        elif payment.kind == Payment.Kind.PAYOUT and order.status == S.APPROVED:
            workflow.move(order, S.COMPLETED)
    return payment


def refresh(payment):
    """Ask the provider about a pending payment, and apply its answer once it is final."""
    provider = get_provider(payment.provider)
    if payment.status != Payment.Status.PENDING or not provider.polls:
        return payment
    with transaction.atomic():
        locked = Payment.objects.select_for_update().select_related("order").get(pk=payment.pk)
        if locked.status != Payment.Status.PENDING:
            return locked
        result = provider.check_status(locked)
        locked.save(update_fields=["provider_state"])
    if result.status != Payment.Status.PENDING:
        return apply_result(locked, result.status, result.failure_reason)
    return locked


def settle_now(payment):
    """Skip a simulated payment's waiting time and settle it (used by the demo seed)."""
    if payment.provider == "simulated" and payment.status == Payment.Status.PENDING:
        payment.refresh_from_db()
        payment.provider_state["settle_at"] = timezone.now().isoformat()
        Payment.objects.filter(pk=payment.pk).update(provider_state=payment.provider_state)
    return refresh(payment)


def refresh_due(limit=50):
    """Settle every pending payment whose time has come. Run on requests and by ``settle_payments``."""
    settled = 0
    for payment in Payment.objects.filter(status=Payment.Status.PENDING, provider="simulated").order_by("created_at")[:limit]:
        if refresh(payment).status != Payment.Status.PENDING:
            settled += 1
    return settled


def submit_pin(payment, pin):
    """The buyer entered a PIN on the simulated phone. Returns an error message or ""."""
    provider = get_provider(payment.provider)
    with transaction.atomic():
        locked = Payment.objects.select_for_update().select_related("order").get(pk=payment.pk)
        if locked.status != Payment.Status.PENDING:
            return ""
        error = provider.submit_pin(locked, pin)
        locked.save(update_fields=["provider_state"])
    refresh(locked)
    return error


def decline(payment):
    """The buyer pressed Cancel on the simulated phone."""
    provider = get_provider(payment.provider)
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.status != Payment.Status.PENDING:
            return locked
        provider.decline(locked)
        locked.save(update_fields=["provider_state"])
    return refresh(locked)


def collection_for(order):
    """The successful payment the buyer made into escrow, if any."""
    return order.payments.filter(kind=Payment.Kind.COLLECTION, status=Payment.Status.SUCCESSFUL).first()


def escrow_released(order):
    return order.payments.filter(kind__in=[Payment.Kind.PAYOUT, Payment.Kind.REFUND],
                                 status=Payment.Status.SUCCESSFUL).exists()


def _send(order, kind, network, phone):
    if escrow_released(order):
        raise PaymentError("The money for this order has already been released.")
    provider = get_provider()
    payment = Payment.objects.create(order=order, kind=kind, network=network, phone=phone,
                                     amount=order.amount, provider=provider.name)
    result = provider.send_money(payment)
    payment.provider_reference = result.provider_reference
    payment.save(update_fields=["provider_reference", "provider_state"])
    if result.status != Payment.Status.PENDING:
        return apply_result(payment, result.status, result.failure_reason)
    # Settles at once if the provider is instant; otherwise it settles later (see ``refresh``).
    return refresh(payment)


def pay_seller(order):
    """Release escrow to the seller's mobile money number. The order must be APPROVED."""
    if order.status != S.APPROVED:
        raise PaymentError("Only an approved order can be paid out.")
    # Read the seller fresh, so a number changed since the order was loaded is used.
    seller = type(order.seller).objects.get(pk=order.seller_id)
    return _send(order, Payment.Kind.PAYOUT, seller.network or Network.MTN, seller.phone)


def send_refund(order, reason="", payment_only=False):
    """Return escrow to the number the buyer paid from."""
    collection = collection_for(order)
    if collection is None:
        raise PaymentError("This order was never paid, so there is nothing to refund.")
    if not payment_only and order.status != S.REFUNDED:
        raise PaymentError("Only a refunded order can be paid back.")
    return _send(order, Payment.Kind.REFUND, collection.network, collection.phone)


# Order actions that move money. Each makes one workflow change, then pays out or refunds.

def approve_order(order, buyer):
    """The buyer inspected the item and accepts it: release escrow to the seller."""
    workflow.move(order, S.APPROVED, user=buyer)
    return pay_seller(order)


def refund_order(order, user, reason):
    """The seller can't fulfil a paid order, or an administrator upholds a dispute."""
    workflow.move(order, S.REFUNDED, user=user, reason=reason)
    return send_refund(order)


def dismiss_dispute(order, staff, reason):
    """An administrator finds for the seller: release escrow to them."""
    workflow.move(order, S.APPROVED, user=staff, reason=reason)
    return pay_seller(order)


def retry_release(order):
    """Try a failed payout or refund again (administrators only, from the order page)."""
    if order.status == S.APPROVED:
        return pay_seller(order)
    if order.status == S.REFUNDED:
        return send_refund(order)
    raise PaymentError("There is no payout or refund waiting for this order.")
