"""The marketplace catalogue: categories and the listings students sell."""

from auditlog.registry import auditlog
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse

MIN_PRICE = 500
LOW_STOCK_LEVEL = 1
MAX_PHOTOS = 5


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    icon = models.CharField(max_length=40, default="tag", help_text="A Bootstrap Icons name, e.g. book.")
    description = models.CharField(max_length=200, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:category", kwargs={"slug": self.slug})


class ListingQuerySet(models.QuerySet):
    def available(self):
        """Listings a buyer can see and order: active, in stock, from an active vendor."""
        return self.filter(status=Listing.Status.ACTIVE, quantity__gt=0,
                           seller__is_active=True, seller__is_vendor=True)


class Listing(models.Model):
    """An item a vendor offers. It stays visible until it is sold out or paused."""

    class Condition(models.TextChoices):
        NEW = "NEW", "New"
        LIKE_NEW = "LIKE_NEW", "Like new"
        GOOD = "GOOD", "Good"
        FAIR = "FAIR", "Fair"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        PAUSED = "PAUSED", "Paused"

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listings")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="listings")
    title = models.CharField(max_length=120)
    description = models.TextField()
    condition = models.CharField(max_length=10, choices=Condition.choices, default=Condition.GOOD)
    price = models.PositiveIntegerField("price (UGX)", validators=[MinValueValidator(MIN_PRICE)])
    quantity = models.PositiveIntegerField("quantity in stock", default=1)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ListingQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "quantity"])]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("catalog:detail", kwargs={"pk": self.pk})

    @property
    def cover(self):
        """The cover photo (first by position), or None. Uses prefetched photos when available."""
        photos = list(self.photos.all())
        return photos[0] if photos else None

    @property
    def in_stock(self):
        return self.quantity > 0

    @property
    def is_available(self):
        return self.status == self.Status.ACTIVE and self.in_stock and self.seller.is_vendor and self.seller.is_active

    @property
    def is_low_stock(self):
        return 0 < self.quantity <= LOW_STOCK_LEVEL

    @property
    def stock_label(self):
        if self.status == self.Status.PAUSED:
            return "Paused"
        if not self.in_stock:
            return "Sold out"
        return f"{self.quantity} in stock"


class ListingPhoto(models.Model):
    """One of up to ``MAX_PHOTOS`` photos of a listing. The lowest position is the cover."""

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="listings/%Y/%m/")
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"Photo {self.position + 1} of {self.listing}"


auditlog.register(Category)
auditlog.register(Listing)
auditlog.register(ListingPhoto)
