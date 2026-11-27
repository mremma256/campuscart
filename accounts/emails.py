"""Send account emails, such as the verification link."""

import logging

from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .tokens import email_verification_token

logger = logging.getLogger(__name__)


def verification_link(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    path = reverse("accounts:verify_email", kwargs={"uidb64": uid, "token": token})
    return request.build_absolute_uri(path)


def send_verification_email(request, user):
    """Email the user a link that confirms their university address."""
    context = {"user": user, "link": verification_link(request, user)}
    body = render_to_string("accounts/email/verify_email.txt", context)
    try:
        send_mail("Confirm your CampusCart account", body, None, [user.email])
    except Exception:  # Never crash sign-up because email is down.
        logger.exception("Could not send the verification email to %s", user.email)
        return False
    return True
