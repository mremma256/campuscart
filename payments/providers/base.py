"""The interface every mobile money provider implements."""

from dataclasses import dataclass


@dataclass
class ProviderResult:
    """What a provider said about a request.

    ``status`` is "PENDING" (not finished yet), "SUCCESSFUL" or "FAILED".
    """

    status: str
    provider_reference: str = ""
    failure_reason: str = ""


class PaymentProvider:
    name = "base"
    # True when the customer approves the payment on a CampusCart page instead of a real phone.
    approves_on_site = False
    # True when CampusCart should ask the provider for news (``check_status``) instead of
    # waiting for a callback. Real MTN and Airtel adapters can do either.
    polls = False

    def request_payment(self, payment):
        """Ask the buyer's phone to approve a payment into escrow (a "collection").

        May record progress in ``payment.provider_state``; the caller saves it.
        """
        raise NotImplementedError

    def send_money(self, payment):
        """Send money from escrow to a phone (a payout or a refund)."""
        raise NotImplementedError

    def check_status(self, payment):
        """Ask the provider where a pending payment has got to."""
        return ProviderResult("PENDING", payment.provider_reference)
