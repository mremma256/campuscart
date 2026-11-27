"""Validators for CampusCart accounts: university email and Ugandan mobile money numbers."""

import re

from django.conf import settings
from django.core.exceptions import ValidationError

# MTN: 076, 077, 078 (and 039 landline-mobile). Airtel: 070, 074, 075.
MTN_PREFIXES = ("76", "77", "78")
AIRTEL_PREFIXES = ("70", "74", "75")

PHONE_RE = re.compile(r"^(?:\+?256|0)(7\d{8})$")


def validate_university_email(value):
    """Only addresses on the university domain may register."""
    domain = settings.UNIVERSITY_EMAIL_DOMAIN.lower()
    if not value or not value.lower().endswith("@" + domain):
        raise ValidationError(
            "Use your university email address ending in @%(domain)s.",
            code="not_university_email",
            params={"domain": domain},
        )


def normalise_phone(value):
    """Return a phone number as 2567XXXXXXXX, or raise ValidationError."""
    cleaned = re.sub(r"[\s-]", "", value or "")
    match = PHONE_RE.match(cleaned)
    if not match:
        raise ValidationError(
            "Enter a Ugandan mobile number, for example 0772 123456.",
            code="invalid_phone",
        )
    return "256" + match.group(1)


def validate_phone(value):
    normalise_phone(value)


def detect_network(phone):
    """Return "MTN", "AIRTEL" or "" for a normalised number."""
    if not phone:
        return ""
    local = phone[3:5] if phone.startswith("256") else ""
    if local in MTN_PREFIXES:
        return "MTN"
    if local in AIRTEL_PREFIXES:
        return "AIRTEL"
    return ""


def local_phone(phone):
    """Show 256772123456 as 0772 123456."""
    if phone and phone.startswith("256") and len(phone) == 12:
        return f"0{phone[3:6]} {phone[6:]}"
    return phone or ""
