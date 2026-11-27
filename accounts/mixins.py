"""Access rules: who may buy, who may sell."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect


class VerifiedRequiredMixin(LoginRequiredMixin):
    """Signed in and with a confirmed university email."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.email_verified:
            messages.warning(request, "Confirm your university email before you buy or sell.")
            return redirect("accounts:profile")
        return super().dispatch(request, *args, **kwargs)


class VendorRequiredMixin(VerifiedRequiredMixin):
    """A verified user who has opened a shop."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.email_verified and not request.user.is_vendor:
            messages.info(request, "Open your shop first. It only takes a minute.")
            return redirect("accounts:shop")
        return super().dispatch(request, *args, **kwargs)
