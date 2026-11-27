"""Tests for sign-up, email verification, profiles and shops."""

import re

from django.core import mail
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import User
from .validators import detect_network, normalise_phone, validate_university_email

PASSWORD = "Campus-pass-2026"


def make_user(email="student@ucu.ac.ug", verified=True, **extra):
    return User.objects.create_user(email=email, password=PASSWORD, email_verified=verified,
                                    first_name=extra.pop("first_name", "Test"), **extra)


class ValidatorTests(TestCase):
    def test_university_email_accepted(self):
        validate_university_email("a.student@ucu.ac.ug")
        validate_university_email("A.Student@UCU.AC.UG")

    def test_other_domains_rejected(self):
        for email in ["someone@gmail.com", "x@ucu.ac.ug.evil.com", "x@notucu.ac.ug"]:
            with self.assertRaises(ValidationError):
                validate_university_email(email)

    def test_phone_normalised(self):
        self.assertEqual(normalise_phone("0772 123456"), "256772123456")
        self.assertEqual(normalise_phone("+256-752-123456"), "256752123456")
        with self.assertRaises(ValidationError):
            normalise_phone("12345")

    def test_network_detected(self):
        self.assertEqual(detect_network("256772123456"), "MTN")
        self.assertEqual(detect_network("256752123456"), "AIRTEL")
        self.assertEqual(detect_network(""), "")


class SignUpTests(TestCase):
    def signup(self, **overrides):
        data = {
            "first_name": "Grace", "last_name": "Achieng", "email": "grace@ucu.ac.ug",
            "phone": "0772123456", "student_number": "S23B12/001", "residence": "Nsibambi Hall",
            "password1": PASSWORD, "password2": PASSWORD,
        }
        data.update(overrides)
        return self.client.post(reverse("accounts:signup"), data, HTTP_HOST="localhost")

    def test_signup_creates_unverified_user_and_sends_link(self):
        response = self.signup()
        self.assertRedirects(response, reverse("accounts:verification_sent"))
        user = User.objects.get(email="grace@ucu.ac.ug")
        self.assertFalse(user.email_verified)
        self.assertEqual(user.phone, "256772123456")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/verify/", mail.outbox[0].body)

    def test_non_university_email_rejected(self):
        response = self.signup(email="grace@gmail.com")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())
        self.assertContains(response, "@ucu.ac.ug")

    def test_duplicate_email_rejected_case_insensitively(self):
        make_user(email="grace@ucu.ac.ug")
        response = self.signup(email="Grace@UCU.ac.ug")
        self.assertContains(response, "already exists")

    def test_verification_link_confirms_email(self):
        self.signup()
        link = re.search(r"http://localhost(/accounts/verify/\S+)", mail.outbox[0].body).group(1)
        self.client.get(link, HTTP_HOST="localhost")
        self.assertTrue(User.objects.get(email="grace@ucu.ac.ug").email_verified)
        # The link cannot be reused to confirm again.
        response = self.client.get(link, HTTP_HOST="localhost")
        self.assertRedirects(response, reverse("home"))

    def test_bad_token_rejected(self):
        user = make_user(verified=False)
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        response = self.client.get(reverse("accounts:verify_email", args=[uid, "bad-token"]), HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 400)
        user.refresh_from_db()
        self.assertFalse(user.email_verified)


class LoginTests(TestCase):
    def test_login_with_email_any_case(self):
        make_user(email="isaac@ucu.ac.ug")
        response = self.client.post(reverse("login"), {"username": "Isaac@UCU.ac.ug", "password": PASSWORD},
                                    HTTP_HOST="localhost")
        self.assertRedirects(response, reverse("home"))


class ShopTests(TestCase):
    def test_unverified_user_cannot_open_shop(self):
        user = make_user(verified=False)
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:shop"), HTTP_HOST="localhost")
        self.assertRedirects(response, reverse("accounts:profile"))

    def test_verified_user_opens_shop(self):
        user = make_user()
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:shop"), {
            "shop_name": "Grace's Books", "shop_description": "Used textbooks", "phone": "0752123456",
        }, HTTP_HOST="localhost")
        self.assertRedirects(response, reverse("catalog:create"))
        user.refresh_from_db()
        self.assertTrue(user.is_vendor)
        self.assertEqual(user.network, "AIRTEL")

    def test_profile_requires_login(self):
        response = self.client.get(reverse("accounts:profile"), HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)


class PageTests(TestCase):
    def test_public_pages_load(self):
        for name in ["home", "how_it_works", "login", "accounts:signup"]:
            response = self.client.get(reverse(name), HTTP_HOST="localhost")
            self.assertEqual(response.status_code, 200, name)
