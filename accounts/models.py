"""User accounts: students sign in with their university email address."""

from auditlog.registry import auditlog
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models

from .validators import detect_network, normalise_phone, validate_phone, validate_university_email


class UserManager(BaseUserManager):
    """Create users keyed by email instead of a username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("email_verified", True)
        return self._create_user(email, password, **extra)


class User(AbstractUser):
    """A verified member of the university community.

    Every user can buy. A user who sets up a shop (``is_vendor``) can also sell.
    """

    username = None
    email = models.EmailField("university email", unique=True, validators=[validate_university_email])
    email_verified = models.BooleanField(default=False)
    phone = models.CharField(
        "mobile money number", max_length=12, blank=True, validators=[validate_phone],
        help_text="The MTN or Airtel number used for payments and payouts.",
    )
    student_number = models.CharField(max_length=20, blank=True)
    residence = models.CharField("hall or hostel", max_length=100, blank=True)

    is_vendor = models.BooleanField("vendor", default=False)
    shop_name = models.CharField(max_length=80, blank=True)
    shop_description = models.CharField(max_length=255, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return self.get_full_name() or self.email

    def save(self, *args, **kwargs):
        self.email = (self.email or "").lower()
        if self.phone:
            self.phone = normalise_phone(self.phone)
        super().save(*args, **kwargs)

    @property
    def network(self):
        """Mobile money network of the user's phone number."""
        return detect_network(self.phone)

    def rating_summary(self):
        """(average rating rounded to one decimal, number of reviews) for a seller."""
        from django.db.models import Avg, Count
        data = self.reviews.aggregate(avg=Avg("rating"), n=Count("id"))
        return (round(data["avg"], 1) if data["avg"] else None, data["n"])

    @property
    def network_label(self):
        return {"MTN": "MTN", "AIRTEL": "Airtel"}.get(self.network, "")

    @property
    def display_shop_name(self):
        return self.shop_name or f"{self.first_name or self.email.split('@')[0]}'s shop"


auditlog.register(User, exclude_fields=["password", "last_login"])
