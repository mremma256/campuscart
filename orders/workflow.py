"""The order workflow. Every status change goes through ``move()``.

``TRANSITIONS`` maps (from, to) to the roles allowed to make that change.
SYSTEM changes are made by CampusCart itself (for example, when a mobile money
payment is confirmed), so they are made with ``user=None``.
"""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from catalog.models import Listing
from notifications.services import notify_order_event

from .models import Order, OrderEvent

S = Order.Status

BUYER, SELLER, STAFF, SYSTEM = "BUYER", "SELLER", "STAFF", "SYSTEM"

TRANSITIONS = {
    (S.PLACED, S.PAID): {SYSTEM},               # Mobile money payment confirmed.
    (S.PLACED, S.CANCELLED): {BUYER, SELLER, STAFF, SYSTEM},
    (S.PAID, S.READY): {SELLER},                # Seller is ready to meet at the safe zone.
    (S.PAID, S.REFUNDED): {SELLER, STAFF},      # Seller can't fulfil: the buyer gets the money back.
    (S.PAID, S.DISPUTED): {BUYER},              # E.g. the seller never turned up.
    (S.READY, S.APPROVED): {BUYER},             # Buyer inspected the item and accepts it.
    (S.READY, S.DISPUTED): {BUYER},             # Item missing, fake or not as described.
    (S.DISPUTED, S.REFUNDED): {STAFF},          # Administrator upholds the dispute.
    (S.DISPUTED, S.APPROVED): {STAFF},          # Administrator dismisses it: release to the seller.
    (S.APPROVED, S.COMPLETED): {SYSTEM},        # Payout to the seller confirmed.
}

# Changes that must say why.
REASON_REQUIRED = {S.CANCELLED, S.DISPUTED, S.REFUNDED}

TIMESTAMPS = {S.PAID: "paid_at", S.READY: "ready_at", S.APPROVED: "approved_at", S.COMPLETED: "completed_at"}


class TransitionError(Exception):
    """The order cannot move to that status from where it is now."""


def roles_for(order, user):
    """The roles a user holds on this order. ``None`` means the system."""
    if user is None:
        return {SYSTEM}
    roles = set()
    if user.pk == order.buyer_id:
        roles.add(BUYER)
    if user.pk == order.seller_id:
        roles.add(SELLER)
    if user.is_staff:
        roles.add(STAFF)
    return roles


def can_move(order, target, user=None):
    allowed = TRANSITIONS.get((order.status, target))
    return bool(allowed) and bool(allowed & roles_for(order, user))


def allowed_targets(order, user):
    """The statuses this user may move the order to now."""
    return [to for (frm, to) in TRANSITIONS if frm == order.status and can_move(order, to, user)]


@transaction.atomic
def move(order, target, user=None, reason=""):
    """Change an order's status, record it in the timeline and apply side effects.

    Raises ``TransitionError`` for a change that isn't in the workflow, and
    ``PermissionDenied`` when the user's role may not make it.
    """
    # Lock the row so two requests can't move the same order at once.
    locked = Order.objects.select_for_update().get(pk=order.pk)
    allowed = TRANSITIONS.get((locked.status, target))
    if not allowed:
        raise TransitionError(
            f"An order that is “{locked.get_status_display().lower()}” cannot become "
            f"“{Order.Status(target).label.lower()}”."
        )
    if not allowed & roles_for(locked, user):
        raise PermissionDenied("You are not allowed to make this change to the order.")
    reason = (reason or "").strip()
    if target in REASON_REQUIRED and not reason:
        raise TransitionError("Please give a reason.")

    previous = locked.status
    locked.status = target
    fields = ["status", "updated_at"]
    if target in TIMESTAMPS:
        setattr(locked, TIMESTAMPS[target], timezone.now())
        fields.append(TIMESTAMPS[target])
    if reason:
        locked.closed_reason = reason
        fields.append("closed_reason")
    locked.save(update_fields=fields)

    # An order cancelled before payment gives its reserved stock back.
    if target == S.CANCELLED:
        Listing.objects.filter(pk=locked.listing_id).update(quantity=F("quantity") + locked.quantity)

    OrderEvent.objects.create(order=locked, from_status=previous, to_status=target, actor=user, note=reason)
    notify_order_event(locked, target, actor=user, note=reason)

    # Keep the caller's object in step with the database.
    for field in fields + ["closed_reason"]:
        setattr(order, field, getattr(locked, field))
    return order
