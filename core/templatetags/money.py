"""Template filters for showing Uganda shillings."""

from django import template
from django.contrib.humanize.templatetags.humanize import intcomma

register = template.Library()


@register.filter
def ugx(value):
    """Show an amount as "UGX 12,000"."""
    if value in (None, ""):
        return ""
    try:
        return f"UGX {intcomma(int(value))}"
    except (TypeError, ValueError):
        return value


@register.filter
def phone(value):
    """Show a stored number as 0772 123456."""
    from accounts.validators import local_phone
    return local_phone(value)
