"""Settles simulated payments as the site is used, so the prototype needs no background worker."""

import logging
import time

from django.conf import settings

logger = logging.getLogger(__name__)

THROTTLE_SECONDS = 2


class SettleDuePaymentsMiddleware:
    """Before handling a request, finish any simulated payments whose time has come.

    Runs at most once every couple of seconds per server process.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.last_run = 0.0

    def __call__(self, request):
        if settings.PAYMENT_PROVIDER == "simulated" and time.monotonic() - self.last_run >= THROTTLE_SECONDS:
            self.last_run = time.monotonic()
            try:
                from .services import refresh_due
                refresh_due()
            except Exception:  # Never break a page because of this.
                logger.exception("Could not settle simulated payments")
        return self.get_response(request)
