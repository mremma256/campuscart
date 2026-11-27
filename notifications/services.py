"""Tell buyers, sellers and administrators about order changes, in the app and by email."""

import logging

from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction

from .models import Notification

logger = logging.getLogger(__name__)


def _ugx(amount):
    return f"UGX {amount:,}"


def messages_for(order, to_status, note=""):
    """Who to tell, and what, when an order reaches ``to_status``. Returns [(user, message)]."""
    ref, title, zone = order.reference, order.title, order.safe_zone.name
    shop, amount = order.seller.display_shop_name, _ugx(order.amount)
    buyer, seller = order.buyer, order.seller
    reason = f" Reason: {note}" if note else ""
    table = {
        "PLACED": [(seller, f"New order {ref} for “{title}”. The buyer is paying now.")],
        "PAID": [
            (seller, f"{ref} is paid and {amount} is in escrow. Arrange the hand-over at {zone}, then mark it ready."),
            (buyer, f"Payment received for {ref}. Your {amount} is safe in escrow."),
        ],
        "READY": [(buyer, f"{shop} is ready to meet you at {zone} for {ref}. Inspect the item, then approve it.")],
        "APPROVED": [(seller, f"The buyer approved {ref}. Your payout of {amount} is on its way.")],
        "COMPLETED": [
            (seller, f"{amount} for {ref} has been sent to your mobile money."),
            (buyer, f"Order {ref} is complete. Thank you for using CampusCart!"),
        ],
        "DISPUTED": [(seller, f"The buyer raised a dispute on {ref}. The money stays in escrow while an administrator reviews it.{reason}")]
        + [(staff, f"New dispute on {ref} (“{title}”) needs a decision.{reason}")
           for staff in get_user_model().objects.filter(is_staff=True, is_active=True)],
        "REFUNDED": [
            (buyer, f"{ref} was refunded. {amount} is on its way back to your mobile money.{reason}"),
            (seller, f"{ref} was refunded to the buyer.{reason}"),
        ],
        "CANCELLED": [(buyer, f"{ref} was cancelled.{reason}"), (seller, f"{ref} was cancelled.{reason}")],
    }
    return table.get(to_status, [])


def notify_order_event(order, to_status, actor=None, note=""):
    """Create notifications for everyone affected except the person who acted, and email them."""
    sent = []
    seen = set()
    for user, message in messages_for(order, to_status, note):
        if user is None or (actor is not None and user.pk == actor.pk) or user.pk in seen:
            continue
        seen.add(user.pk)
        sent.append(Notification.objects.create(user=user, order=order, message=message))
    if sent:
        transaction.on_commit(lambda: _email(sent))
    return sent


def _email(notifications):
    for n in notifications:
        try:
            send_mail(f"CampusCart: {n.order.reference}" if n.order else "CampusCart",
                      f"Hello {n.user.first_name or 'there'},\n\n{n.message}\n\nCampusCart", None, [n.user.email])
        except Exception:  # Email must never break an order.
            logger.exception("Could not email notification %s", n.pk)
