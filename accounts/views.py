"""Sign-up, email verification, profile and shop set-up."""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views import View
from django.views.generic import CreateView, UpdateView

from .emails import send_verification_email
from .forms import EmailLoginForm, ProfileForm, ShopForm, SignUpForm
from .mixins import VerifiedRequiredMixin
from .models import User
from .tokens import email_verification_token


class SignUpView(CreateView):
    form_class = SignUpForm
    template_name = "accounts/signup.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        login(self.request, user, backend="django.contrib.auth.backends.ModelBackend")
        send_verification_email(self.request, user)
        messages.success(self.request, f"Welcome, {user.first_name}! We've sent a confirmation link to {user.email}.")
        return redirect("accounts:verification_sent")


class EmailLoginView(LoginView):
    form_class = EmailLoginForm
    redirect_authenticated_user = True


class VerificationSentView(LoginRequiredMixin, View):
    def get(self, request):
        if request.user.email_verified:
            return redirect("home")
        return render(request, "accounts/verification_sent.html")


class VerifyEmailView(View):
    """Open the link from the email to confirm the address."""

    def get(self, request, uidb64, token):
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            user = None
        if user is not None and user.email_verified:
            messages.info(request, "Your email is already confirmed.")
            return redirect("home")
        if user is None or not email_verification_token.check_token(user, token):
            return render(request, "accounts/verify_failed.html", status=400)
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        messages.success(request, "Your university email is confirmed. You can now buy and sell.")
        return redirect("home")


class ResendVerificationView(LoginRequiredMixin, View):
    def post(self, request):
        if request.user.email_verified:
            messages.info(request, "Your email is already confirmed.")
        elif send_verification_email(request, request.user):
            messages.success(request, f"We've sent a new link to {request.user.email}.")
        else:
            messages.error(request, "We couldn't send the email just now. Please try again shortly.")
        return redirect(request.META.get("HTTP_REFERER") or "home")


class ProfileView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "accounts/profile.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, "Your profile has been saved.")
        return super().form_valid(form)


class ShopView(VerifiedRequiredMixin, UpdateView):
    """Open a shop, or edit its details."""

    form_class = ShopForm
    template_name = "accounts/shop.html"

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        user = form.save(commit=False)
        opening = not user.is_vendor
        user.is_vendor = True
        user.save()
        if opening:
            messages.success(self.request, f"{user.shop_name} is open. Add your first listing.")
            return redirect("catalog:create")
        else:
            messages.success(self.request, "Your shop details have been saved.")
        return redirect("accounts:shop")
