"""URLs for sign-up, sign-in, verification and profile pages."""

from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views

app_name = "accounts"

urlpatterns = [
    path("signup/", views.SignUpView.as_view(), name="signup"),
    path("verify/sent/", views.VerificationSentView.as_view(), name="verification_sent"),
    path("verify/resend/", views.ResendVerificationView.as_view(), name="resend_verification"),
    path("verify/<uidb64>/<token>/", views.VerifyEmailView.as_view(), name="verify_email"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("shop/", views.ShopView.as_view(), name="shop"),
]

# Django's own auth views (sign in, sign out, password change and reset) keep their global names.
auth_urlpatterns = [
    path("login/", views.EmailLoginView.as_view(), name="login"),
    path("", include("django.contrib.auth.urls")),
]
