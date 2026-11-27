"""A pretend MTN MoMo / Airtel Money service for the prototype. No real money moves.

It behaves like the real networks, with waiting included:

1. Checkout sends a prompt to the buyer's (simulated) phone. The prompt expires
   after ``SIMULATED_PIN_TIMEOUT_SECONDS`` if nobody answers.
2. The buyer enters a PIN. ``0000`` is treated as a wrong PIN; three wrong PINs
   cancel the payment. Pressing Cancel declines it.
3. The network then "processes" the payment for a few seconds
   (``SIMULATED_PROCESSING_SECONDS``) before it succeeds and a confirmation SMS
   arrives. Numbers ending in 999 fail at this point (not enough money).
4. Payouts and refunds take ``SIMULATED_TRANSFER_SECONDS`` and then succeed,
   except to numbers ending in 999.

Progress lives in ``payment.provider_state``. ``check_status`` reports the result
once its time has come, so no background worker is needed.
"""

import random
import uuid
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .base import PaymentProvider, ProviderResult

FAILING_SUFFIX = "999"
WRONG_PIN = "0000"
MAX_PIN_ATTEMPTS = 3
ESCROW_NAME = "CAMPUSCART ESCROW"


def _later(seconds_range):
    low, high = seconds_range
    return (timezone.now() + timedelta(seconds=random.randint(low, high))).isoformat()


def _transaction_id():
    return str(random.randint(10**9, 10**10 - 1))


def _local(phone):
    return f"0{phone[3:6]} {phone[6:]}" if phone.startswith("256") and len(phone) == 12 else phone


class SimulatedProvider(PaymentProvider):
    name = "simulated"
    approves_on_site = True
    polls = True

    # Starting a payment

    def request_payment(self, payment):
        expires = timezone.now() + timedelta(seconds=settings.SIMULATED_PIN_TIMEOUT_SECONDS)
        payment.provider_state = {"stage": "awaiting_pin", "expires_at": expires.isoformat(), "attempts": 0}
        return ProviderResult("PENDING", provider_reference=f"SIM-{uuid.uuid4().hex[:12].upper()}")

    def send_money(self, payment):
        fails = payment.phone.endswith(FAILING_SUFFIX)
        payment.provider_state = {
            "stage": "processing", "settle_at": _later(settings.SIMULATED_TRANSFER_SECONDS),
            "outcome": "FAILED" if fails else "SUCCESSFUL",
            "reason": "The receiving wallet could not be credited." if fails else "",
        }
        return ProviderResult("PENDING", provider_reference=f"SIM-{uuid.uuid4().hex[:12].upper()}")

    # The buyer's phone

    def submit_pin(self, payment, pin):
        """The buyer typed a PIN and pressed Send. Returns an error message, or "" if accepted."""
        state = payment.provider_state
        if state.get("stage") != "awaiting_pin":
            return ""
        if not (pin.isdigit() and 4 <= len(pin) <= 5):
            return "Enter your 4 or 5 digit PIN."
        if pin == WRONG_PIN:
            state["attempts"] = state.get("attempts", 0) + 1
            left = MAX_PIN_ATTEMPTS - state["attempts"]
            if left <= 0:
                self._finish(state, "FAILED", "Too many wrong PIN attempts. The payment was cancelled.")
                return ""
            return f"Wrong PIN. {left} attempt{'s' if left != 1 else ''} left."
        fails = payment.phone.endswith(FAILING_SUFFIX)
        state.update({
            "stage": "processing", "settle_at": _later(settings.SIMULATED_PROCESSING_SECONDS),
            "outcome": "FAILED" if fails else "SUCCESSFUL",
            "reason": "Not enough money on your wallet to complete this payment." if fails else "",
        })
        return ""

    def decline(self, payment):
        self._finish(payment.provider_state, "FAILED", "You cancelled the payment on your phone.")

    # Progress

    def check_status(self, payment):
        state = payment.provider_state
        now = timezone.now()
        if state.get("stage") == "awaiting_pin":
            expires = parse_datetime(state.get("expires_at", "")) if state.get("expires_at") else None
            if expires and now >= expires:
                self._finish(state, "FAILED", "The prompt expired because no PIN was entered in time.")
        elif state.get("stage") == "processing":
            settle_at = parse_datetime(state.get("settle_at", "")) if state.get("settle_at") else None
            if settle_at is None or now >= settle_at:
                state["stage"] = "settled"
        if state.get("stage") == "settled":
            if state.get("outcome") == "SUCCESSFUL":
                state.setdefault("txn_id", _transaction_id())
                state.setdefault("sms", self.sms_text(payment, state["txn_id"]))
            return ProviderResult(state.get("outcome", "FAILED"), payment.provider_reference, state.get("reason", ""))
        return ProviderResult("PENDING", payment.provider_reference)

    def seconds_left(self, payment):
        """Seconds until the prompt expires (awaiting PIN) or processing ends."""
        state = payment.provider_state
        key = "expires_at" if state.get("stage") == "awaiting_pin" else "settle_at"
        when = parse_datetime(state[key]) if state.get(key) else None
        return max(0, int((when - timezone.now()).total_seconds())) if when else 0

    @staticmethod
    def _finish(state, outcome, reason):
        state.update({"stage": "settled", "outcome": outcome, "reason": reason})

    @staticmethod
    def sms_text(payment, txn_id):
        amount = f"UGX {payment.amount:,}"
        when = timezone.localtime().strftime("%d/%m/%Y %H:%M")
        ref = payment.order.reference
        if payment.kind == "COLLECTION":
            return (f"You have paid {amount} to {ESCROW_NAME} for order {ref} on {when}. "
                    f"Fee: UGX 0. Transaction ID: {txn_id}.")
        return (f"You have received {amount} from {ESCROW_NAME} for order {ref} on {when}. "
                f"Transaction ID: {txn_id}. Number: {_local(payment.phone)}.")
