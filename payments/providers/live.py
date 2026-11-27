"""Placeholder for the real MTN MoMo and Airtel Money sandbox adapters.

The plan (buffer days) is to call:

- MTN MoMo Collections ``requesttopay`` and Disbursements ``transfer``
  (sandbox.momodeveloper.mtn.com), with an API user, API key and
  subscription key from the environment.
- Airtel Money ``merchant/v1/payments`` and ``standard/v1/disbursements``
  (openapiuat.airtel.africa), with a client ID and secret.

Both send the result to ``/payments/callback/<provider>/``. Until the keys
exist, using this provider is a configuration error.
"""

from django.core.exceptions import ImproperlyConfigured

from .base import PaymentProvider


class LiveProvider(PaymentProvider):
    def __init__(self, network):
        self.name = network
        raise ImproperlyConfigured(
            f"The {network} sandbox adapter isn't set up yet. Use PAYMENT_PROVIDER=simulated."
        )
