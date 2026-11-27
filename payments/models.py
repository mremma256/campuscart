"""Mobile money transactions. Together they form the escrow ledger for each order.

- COLLECTION: the buyer pays CampusCart, and the money is held in escrow.
- PAYOUT: escrow is released to the seller after the buyer approves.
- REFUND: escrow goes back to the buyer.

Database constraints make sure an order is collected at most once, and that its
escrow is released (paid out or refunded) at most once.
"""

import uuid

from auditlog.registry import auditlog
from django.db import models
from django.db.models import Q


class Network(models.TextChoices):
    MTN = "MTN", "MTN Mobile Money"
    AIRTEL = "AIRTEL", "Airtel Money"


class Payment(models.Model):
    class Kind(models.TextChoices):
        COLLECTION = "COLLECTION", "Payment into escrow"
        PAYOUT = "PAYOUT", "Payout to seller"
        REFUND = "REFUND", "Refund to buyer"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Waiting for approval"
        SUCCESSFUL = "SUCCESSFUL", "Successful"
        FAILED = "FAILED", "Failed"

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    network = models.CharField(max_length=6, choices=Network.choices)
    phone = models.CharField(max_length=12)
    amount = models.PositiveIntegerField("amount (UGX)")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    provider = models.CharField(max_length=20, help_text="Which payment provider handled it, e.g. simulated.")
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False,
                                 help_text="Our reference, sent to the provider.")
    provider_reference = models.CharField(max_length=64, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    provider_state = models.JSONField(default=dict, blank=True,
                                      help_text="Provider-specific progress, e.g. the simulated phone's stage.")
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["order"], condition=Q(kind="COLLECTION", status="SUCCESSFUL"),
                name="one_successful_collection_per_order",
            ),
            models.UniqueConstraint(
                fields=["order"], condition=Q(kind__in=["PAYOUT", "REFUND"], status="SUCCESSFUL"),
                name="escrow_released_once_per_order",
            ),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount} for {self.order.reference} ({self.status})"

    @property
    def is_pending(self):
        return self.status == self.Status.PENDING

    @property
    def stage(self):
        """Where a payment is: awaiting_pin, processing, done or failed."""
        if self.status == self.Status.SUCCESSFUL:
            return "done"
        if self.status == self.Status.FAILED:
            return "failed"
        return self.provider_state.get("stage", "processing")

    @property
    def status_label(self):
        """A friendlier status for screens: says what a pending payment is waiting for."""
        if self.status == self.Status.PENDING:
            return "Waiting for PIN" if self.stage == "awaiting_pin" else "Processing"
        return self.get_status_display()

    @property
    def sms(self):
        """The (simulated) confirmation text message, if there is one."""
        return self.provider_state.get("sms", "")

    @property
    def network_short(self):
        return {"MTN": "MTN MoMo", "AIRTEL": "Airtel Money"}.get(self.network, self.network)


auditlog.register(Payment)
