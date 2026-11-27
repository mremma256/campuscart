"""Placing orders: reserve stock and record the first timeline event."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F

from catalog.models import Listing
from notifications.services import notify_order_event

from .models import Order, OrderEvent


@transaction.atomic
def place_order(buyer, listing, quantity, safe_zone, note=""):
    """Create an order and reserve the stock. Raises ValidationError if it can't be bought."""
    locked = Listing.objects.select_for_update().select_related("seller").get(pk=listing.pk)
    if locked.seller_id == buyer.pk:
        raise ValidationError("You can't buy your own listing.")
    if not locked.is_available:
        raise ValidationError("Sorry, this item is no longer available.")
    if quantity < 1:
        raise ValidationError("Choose at least one.")
    if quantity > locked.quantity:
        raise ValidationError(f"Only {locked.quantity} left in stock.")
    if not safe_zone.is_active:
        raise ValidationError("Choose an open safe zone.")

    Listing.objects.filter(pk=locked.pk).update(quantity=F("quantity") - quantity)
    order = Order.objects.create(
        buyer=buyer, seller=locked.seller, listing=locked, title=locked.title,
        unit_price=locked.price, quantity=quantity, safe_zone=safe_zone, buyer_note=note,
    )
    OrderEvent.objects.create(order=order, to_status=Order.Status.PLACED, actor=buyer, note="Order placed.")
    notify_order_event(order, Order.Status.PLACED, actor=buyer)
    return order
