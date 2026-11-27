"""Tests for the vendor dashboard, reconciliation and CSV export."""

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Category, Listing
from orders import workflow
from orders.models import Order, SafeZone
from orders.services import place_order
from payments import services as pay
from payments.models import Payment

from . import reports

PASSWORD = "Campus-pass-2026"
H = {"HTTP_HOST": "localhost"}
S = Order.Status


class VendorReportTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(email="seller@ucu.ac.ug", password=PASSWORD, email_verified=True,
                                               is_vendor=True, shop_name="Books", phone="0750000001")
        self.other = User.objects.create_user(email="other@ucu.ac.ug", password=PASSWORD, email_verified=True,
                                              is_vendor=True, shop_name="Other", phone="0750000003")
        self.buyer = User.objects.create_user(email="buyer@ucu.ac.ug", password=PASSWORD, email_verified=True,
                                              phone="0770000002")
        cat = Category.objects.get(slug="textbooks")
        self.book = Listing.objects.create(seller=self.seller, category=cat, title="Calculus", description="x",
                                           price=40000, quantity=5)
        self.theirs = Listing.objects.create(seller=self.other, category=cat, title="Their book", description="x",
                                             price=10000, quantity=5)
        zone = SafeZone.objects.first()
        # One completed sale, one paid (in escrow), and one sale for another vendor.
        self.done = place_order(self.buyer, self.book, 1, zone)
        self.collect(self.done)
        workflow.move(self.done, S.READY, user=self.seller)
        pay.approve_order(self.done, self.buyer)
        self.paid = place_order(self.buyer, self.book, 2, zone)
        self.collect(self.paid)
        other_order = place_order(self.buyer, self.theirs, 1, zone)
        self.collect(other_order)

    def collect(self, order):
        pay.apply_result(pay.start_collection(order, "MTN", "256770000002"), Payment.Status.SUCCESSFUL)

    def test_dashboard_stats(self):
        stats = reports.dashboard_stats(self.seller)
        self.assertEqual(stats["items_in_stock"], 2)
        self.assertEqual(stats["needs_action"], 1)
        self.assertEqual(stats["in_escrow"], 80000)
        self.assertEqual(stats["sales_week"], 40000)
        self.assertEqual(stats["paid_out_total"], 40000)

    def test_daily_sales_has_14_days_and_todays_total(self):
        sales = reports.daily_sales(self.seller)
        self.assertEqual(len(sales), 14)
        self.assertEqual(sales[-1]["total"], 40000)

    def test_reconciliation_summary_balances(self):
        summary = reports.reconciliation_summary(reports.ledger(self.seller))
        self.assertEqual(summary["collected"], 120000)
        self.assertEqual(summary["paid_out"], 40000)
        self.assertEqual(summary["difference"], 80000)

    def test_dashboard_page(self):
        self.client.force_login(self.seller)
        response = self.client.get(reverse("vendors:dashboard"), **H)
        self.assertContains(response, "UGX 80,000")
        self.assertContains(response, "salesChart")

    def test_reconciliation_only_shows_own_orders(self):
        self.client.force_login(self.seller)
        response = self.client.get(reverse("vendors:reconciliation"), **H)
        self.assertContains(response, self.done.reference)
        self.assertNotContains(response, "Their book")

    def test_csv_export(self):
        self.client.force_login(self.seller)
        response = self.client.get(reverse("vendors:reconciliation_csv"), **H)
        self.assertEqual(response["Content-Type"], "text/csv")
        body = response.content.decode()
        self.assertIn("Payout to seller", body)
        self.assertIn(self.done.reference, body)
        self.assertNotIn("Their book", body)
        self.assertEqual(len(body.strip().splitlines()), 4)  # Header, 2 collections, 1 payout.

    def test_bad_dates_fall_back_to_last_30_days(self):
        self.client.force_login(self.seller)
        response = self.client.get(reverse("vendors:reconciliation"), {"start": "nonsense", "end": "2026-13-40"}, **H)
        self.assertEqual(response.status_code, 200)

    def test_buyers_cannot_open_vendor_pages(self):
        self.client.force_login(self.buyer)
        for name in ["vendors:dashboard", "vendors:reconciliation", "vendors:reconciliation_csv"]:
            self.assertRedirects(self.client.get(reverse(name), **H), reverse("accounts:shop"))


class SeedHistoryTests(TestCase):
    def test_seed_creates_sales_history(self):
        call_command("seed_demo", verbosity=0)
        call_command("seed_demo", verbosity=0)
        seller = User.objects.get(email="techseller@ucu.ac.ug")
        self.assertGreater(sum(d["total"] for d in reports.daily_sales(seller)), 0)
        self.assertEqual(Order.objects.filter(buyer__email="buyer2@ucu.ac.ug").count(), 12)
