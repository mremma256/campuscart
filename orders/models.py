"""Orders and the campus safe zones where buyers and sellers meet."""

import secrets

from auditlog.registry import auditlog
from django.conf import settings
from django.db import models
from django.urls import reverse

REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # No 0/O or 1/I.


class SafeZone(models.Model):
    """A busy, supervised place on campus where hand-overs happen."""

    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=200, blank=True)
    hours = models.CharField(max_length=80, blank=True, help_text="When it is staffed, e.g. 8 am to 8 pm.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


def new_reference():
    return "CC-" + "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(6))


class Order(models.Model):
    """One purchase of one listing. Status changes only through ``orders.workflow.move``."""

    class Status(models.TextChoices):
        PLACED = "PLACED", "Awaiting payment"
        PAID = "PAID", "Paid, held in escrow"
        READY = "READY", "Ready for hand-over"
        APPROVED = "APPROVED", "Approved, paying seller"
        COMPLETED = "COMPLETED", "Completed"
        DISPUTED = "DISPUTED", "Disputed"
        REFUNDED = "REFUNDED", "Refunded"
        CANCELLED = "CANCELLED", "Cancelled"

    OPEN_STATUSES = [Status.PLACED, Status.PAID, Status.READY, Status.APPROVED, Status.DISPUTED]
    ESCROW_STATUSES = [Status.PAID, Status.READY, Status.DISPUTED]

    reference = models.CharField(max_length=12, unique=True, default=new_reference, editable=False)
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchases")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sales")
    listing = models.ForeignKey("catalog.Listing", on_delete=models.PROTECT, related_name="orders")
    # Copied from the listing when the order is placed, so later edits don't change the deal.
    title = models.CharField(max_length=120)
    unit_price = models.PositiveIntegerField()
    quantity = models.PositiveIntegerField(default=1)
    amount = models.PositiveIntegerField("total (UGX)")

    safe_zone = models.ForeignKey(SafeZone, on_delete=models.PROTECT, related_name="orders")
    buyer_note = models.CharField("note for the seller", max_length=255, blank=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLACED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    closed_reason = models.TextField(blank=True, help_text="Why the order was cancelled, disputed or refunded.")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status"]), models.Index(fields=["seller", "status"])]

    def __str__(self):
        return f"{self.reference}: {self.title}"

    def get_absolute_url(self):
        return reverse("orders:detail", kwargs={"reference": self.reference})

    def save(self, *args, **kwargs):
        self.amount = self.unit_price * self.quantity
        super().save(*args, **kwargs)

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    @property
    def money_in_escrow(self):
        return self.status in self.ESCROW_STATUSES

    @property
    def status_tone(self):
        """CSS tone for the status pill."""
        return {
            self.Status.PLACED: "wait", self.Status.PAID: "wait", self.Status.READY: "wait",
            self.Status.APPROVED: "ok", self.Status.COMPLETED: "ok", self.Status.DISPUTED: "bad",
            self.Status.REFUNDED: "neutral", self.Status.CANCELLED: "neutral",
        }[self.status]


class OrderEvent(models.Model):
    """One step in an order's history, shown as a timeline."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    from_status = models.CharField(max_length=10, choices=Order.Status.choices, blank=True)
    to_status = models.CharField(max_length=10, choices=Order.Status.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="+", help_text="Empty when CampusCart made the change itself.")
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.order.reference}: {self.from_status or 'new'} → {self.to_status}"


auditlog.register(SafeZone)
auditlog.register(Order)
auditlog.register(OrderEvent)


class Review(models.Model):
    """The buyer's rating of the seller after a completed order."""

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="review")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(choices=[(i, f"{i} star{'s' if i > 1 else ''}") for i in range(5, 0, -1)])
    comment = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="rating_1_to_5")]

    def __str__(self):
        return f"{self.rating}/5 for {self.seller} on {self.order.reference}"


auditlog.register(Review)
