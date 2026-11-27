"""Payment providers. Pick one with the PAYMENT_PROVIDER setting.

Every provider has the same interface (see ``base.PaymentProvider``), so the
simulated provider used in the prototype can be swapped for real MTN MoMo and
Airtel Money sandbox adapters without changing any other code.
"""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .base import PaymentProvider, ProviderResult
from .simulated import SimulatedProvider


def get_provider(name=None):
    name = name or settings.PAYMENT_PROVIDER
    if name == "simulated":
        return SimulatedProvider()
    if name in ("mtn", "airtel"):
        from .live import LiveProvider
        return LiveProvider(name)
    raise ImproperlyConfigured(f"Unknown PAYMENT_PROVIDER {name!r}. Use 'simulated', 'mtn' or 'airtel'.")


__all__ = ["PaymentProvider", "ProviderResult", "SimulatedProvider", "get_provider"]
