"""Security sweep: logged-out and cross-user access is refused on every private page."""

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Listing
from orders.models import Order
from payments.models import Payment

H = {"HTTP_HOST": "localhost"}


class SecuritySweepTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.buyer = User.objects.get(email="buyer@ucu.ac.ug")
        cls.seller = User.objects.get(email="seller@ucu.ac.ug")
        cls.stranger = User.objects.create_user(email="stranger@ucu.ac.ug", password="x", email_verified=True,
                                                is_vendor=True, shop_name="Stranger", phone="0770000999")
        cls.order = Order.objects.filter(buyer=cls.buyer, seller=cls.seller).first()
        cls.payment = Payment.objects.filter(order__buyer=cls.buyer).first()
        cls.listing = Listing.objects.filter(seller=cls.seller).first()

    def private_get_urls(self):
        return [
            reverse("accounts:profile"), reverse("accounts:shop"), reverse("password_change"),
            reverse("orders:purchases"), reverse("orders:sales"), self.order.get_absolute_url(),
            reverse("payments:checkout", args=[self.order.reference]),
            reverse("payments:status", args=[self.payment.reference]),
            reverse("catalog:my_listings"), reverse("catalog:create"), reverse("catalog:edit", args=[self.listing.pk]),
            reverse("vendors:dashboard"), reverse("vendors:reconciliation"), reverse("vendors:reconciliation_csv"),
            reverse("notifications:list"), reverse("manage_disputes"), reverse("manage_ledger"),
        ]

    def private_post_urls(self):
        ref = self.order.reference
        return [
            reverse("orders:place", args=[self.listing.pk]),
            *[reverse("orders:action", args=[ref, a]) for a in ["cancel", "ready", "approve", "dispute", "refund",
                                                                 "dismiss", "retry"]],
            reverse("orders:review", args=[ref]),
            reverse("payments:simulate", args=[self.payment.reference]),
            reverse("catalog:toggle", args=[self.listing.pk]),
            reverse("notifications:read_all"), reverse("accounts:resend_verification"),
        ]

    def test_logged_out_users_are_sent_to_sign_in(self):
        for url in self.private_get_urls() + self.private_post_urls():
            response = self.client.post(url, **H) if url in self.private_post_urls() else self.client.get(url, **H)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn(reverse("login"), response.url, url)

    def test_strangers_cannot_see_or_change_someone_elses_order(self):
        self.client.force_login(self.stranger)
        before = (self.order.status, Payment.objects.count())
        for url in [self.order.get_absolute_url(), reverse("payments:checkout", args=[self.order.reference]),
                    reverse("payments:status", args=[self.payment.reference])]:
            self.assertEqual(self.client.get(url, **H).status_code, 404, url)
        for url in self.private_post_urls()[1:10]:
            self.assertIn(self.client.post(url, {"reason": "x", "rating": 5, "decision": "approve", "pin": "1234"},
                                           **H).status_code, (302, 404), url)
        self.order.refresh_from_db()
        self.assertEqual((self.order.status, Payment.objects.count()), before)

    def test_vendor_cannot_edit_another_vendors_listing(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(reverse("catalog:edit", args=[self.listing.pk]), **H).status_code, 404)

    def test_students_cannot_open_staff_pages(self):
        self.client.force_login(self.seller)
        for name in ["manage_disputes", "manage_ledger"]:
            self.assertEqual(self.client.get(reverse(name), **H).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:index"), **H).status_code, 302)

    def test_vendor_reports_only_show_own_sales(self):
        self.client.force_login(self.stranger)
        body = self.client.get(reverse("vendors:reconciliation_csv"), **H).content.decode()
        self.assertEqual(len(body.strip().splitlines()), 1)  # Header only.

    def test_public_pages_open_without_sign_in(self):
        for url in [reverse("home"), reverse("how_it_works"), reverse("catalog:list"),
                    self.listing.get_absolute_url(), reverse("login"), reverse("accounts:signup")]:
            self.assertEqual(self.client.get(url, **H).status_code, 200, url)

    def test_callback_rejects_unsigned_requests(self):
        response = self.client.post(reverse("payments:callback", args=["simulated"]),
                                    '{"reference": "%s", "status": "SUCCESSFUL"}' % self.payment.reference,
                                    content_type="application/json", **H)
        self.assertEqual(response.status_code, 403)

    def test_security_headers(self):
        response = self.client.get(reverse("home"), **H)
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["Referrer-Policy"], "same-origin")
