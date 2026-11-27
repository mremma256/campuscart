"""Tests for notifications, staff pages and the housekeeping commands."""

from datetime import timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from catalog.models import Category, Listing
from orders import workflow
from orders.models import Order, SafeZone
from orders.services import place_order
from payments import services as pay
from payments.models import Payment

from .models import Notification

PASSWORD = "Campus-pass-2026"
H = {"HTTP_HOST": "localhost"}
S = Order.Status


class Base(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(email="seller@ucu.ac.ug", password=PASSWORD, email_verified=True,
                                               is_vendor=True, shop_name="Books", phone="0750000001",
                                               first_name="Brian")
        self.buyer = User.objects.create_user(email="buyer@ucu.ac.ug", password=PASSWORD, email_verified=True,
                                              phone="0770000002", first_name="Grace")
        self.staff = User.objects.create_user(email="admin@ucu.ac.ug", password=PASSWORD, email_verified=True,
                                              is_staff=True)
        self.listing = Listing.objects.create(seller=self.seller, category=Category.objects.get(slug="textbooks"),
                                              title="Calculus", description="x", price=40000, quantity=3)
        self.order = place_order(self.buyer, self.listing, 1, SafeZone.objects.first())

    def pay(self, order=None):
        order = order or self.order
        pay.apply_result(pay.start_collection(order, "MTN", "256770000002"), Payment.Status.SUCCESSFUL)

    def notes(self, user):
        return list(Notification.objects.filter(user=user).values_list("message", flat=True))


class NotificationTests(Base):
    def test_seller_told_about_new_order_but_not_buyer(self):
        self.assertEqual(len(self.notes(self.seller)), 1)
        self.assertIn("New order", self.notes(self.seller)[0])
        self.assertEqual(self.notes(self.buyer), [])

    def test_payment_notifies_both_parties(self):
        self.pay()
        self.assertTrue(any("is paid" in m for m in self.notes(self.seller)))
        self.assertTrue(any("Payment received" in m for m in self.notes(self.buyer)))

    def test_dispute_notifies_seller_and_staff_not_buyer(self):
        self.pay()
        workflow.move(self.order, S.READY, user=self.seller)
        before = len(self.notes(self.buyer))
        workflow.move(self.order, S.DISPUTED, user=self.buyer, reason="Torn cover")
        self.assertEqual(len(self.notes(self.buyer)), before)
        self.assertTrue(any("Torn cover" in m for m in self.notes(self.seller)))
        self.assertTrue(any("needs a decision" in m for m in self.notes(self.staff)))

    def test_notifications_are_emailed(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.pay()
        recipients = {m.to[0] for m in mail.outbox}
        self.assertIn("seller@ucu.ac.ug", recipients)
        self.assertIn("buyer@ucu.ac.ug", recipients)

    def test_bell_count_and_opening_marks_read(self):
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("home"), **H), 'class="bell-count">1<')
        note = Notification.objects.get(user=self.seller)
        response = self.client.get(reverse("notifications:open", args=[note.pk]), **H)
        self.assertRedirects(response, self.order.get_absolute_url())
        note.refresh_from_db()
        self.assertTrue(note.is_read)

    def test_cannot_open_someone_elses_notification(self):
        note = Notification.objects.get(user=self.seller)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("notifications:open", args=[note.pk]), **H).status_code, 404)

    def test_mark_all_read(self):
        self.pay()
        self.client.force_login(self.seller)
        self.client.post(reverse("notifications:read_all"), **H)
        self.assertFalse(Notification.objects.filter(user=self.seller, is_read=False).exists())


class StaffPageTests(Base):
    def test_staff_pages_refused_to_students(self):
        self.client.force_login(self.buyer)
        for name in ["manage_disputes", "manage_ledger"]:
            self.assertEqual(self.client.get(reverse(name), **H).status_code, 403)

    def test_logged_out_redirected(self):
        response = self.client.get(reverse("manage_disputes"), **H)
        self.assertIn(reverse("login"), response.url)

    def test_dispute_queue_lists_disputes_and_failed_payouts(self):
        self.pay()
        workflow.move(self.order, S.READY, user=self.seller)
        workflow.move(self.order, S.DISPUTED, user=self.buyer, reason="Torn cover")
        stuck = place_order(self.buyer, self.listing, 1, SafeZone.objects.first())
        self.pay(stuck)
        workflow.move(stuck, S.READY, user=self.seller)
        self.seller.phone = "0750000999"
        self.seller.save()
        pay.approve_order(stuck, self.buyer)  # Payout fails.
        self.client.force_login(self.staff)
        response = self.client.get(reverse("manage_disputes"), **H)
        self.assertContains(response, self.order.reference)
        self.assertContains(response, "Torn cover")
        self.assertContains(response, stuck.reference)

    def test_ledger_totals_and_filter(self):
        self.pay()
        self.client.force_login(self.staff)
        response = self.client.get(reverse("manage_ledger"), **H)
        self.assertEqual(response.context["totals"]["held"], 40000)
        response = self.client.get(reverse("manage_ledger"), {"kind": "PAYOUT"}, **H)
        self.assertEqual(len(response.context["payments"]), 0)


class HousekeepingTests(Base):
    def test_unpaid_orders_cancelled_after_24_hours(self):
        fresh = place_order(self.buyer, self.listing, 1, SafeZone.objects.first())
        Order.objects.filter(pk=self.order.pk).update(created_at=timezone.now() - timedelta(hours=25))
        call_command("cancel_unpaid_orders", stdout=StringIO())
        self.order.refresh_from_db()
        fresh.refresh_from_db()
        self.assertEqual(self.order.status, S.CANCELLED)
        self.assertEqual(fresh.status, S.PLACED)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.quantity, 2)  # One back on sale, one still reserved.

    def test_order_with_pending_payment_not_cancelled(self):
        pay.start_collection(self.order, "MTN", "256770000002")
        Order.objects.filter(pk=self.order.pk).update(created_at=timezone.now() - timedelta(hours=25))
        call_command("cancel_unpaid_orders", stdout=StringIO())
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, S.PLACED)

    def test_handover_reminders_once_a_day(self):
        self.pay()
        Order.objects.filter(pk=self.order.pk).update(paid_at=timezone.now() - timedelta(days=4))
        call_command("remind_handovers", stdout=StringIO())
        call_command("remind_handovers", stdout=StringIO())
        reminders = [m for m in self.notes(self.seller) if m.startswith("Reminder:")]
        self.assertEqual(len(reminders), 1)
