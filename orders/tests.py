"""Tests for placing orders, the order workflow and who may see an order."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Category, Listing

from . import workflow
from .models import Order, OrderEvent, SafeZone
from .services import place_order

PASSWORD = "Campus-pass-2026"
H = {"HTTP_HOST": "localhost"}
S = Order.Status


def user(email, **extra):
    return User.objects.create_user(email=email, password=PASSWORD, email_verified=True,
                                    first_name=email.split("@")[0].title(), **extra)


class OrderTestCase(TestCase):
    def setUp(self):
        self.seller = user("seller@ucu.ac.ug", is_vendor=True, shop_name="Books", phone="0770000001")
        self.buyer = user("buyer@ucu.ac.ug", phone="0750000002")
        self.stranger = user("stranger@ucu.ac.ug")
        self.staff = user("admin@ucu.ac.ug", is_staff=True)
        self.zone = SafeZone.objects.first()
        self.listing = Listing.objects.create(
            seller=self.seller, category=Category.objects.get(slug="textbooks"), title="Calculus",
            description="Stewart", price=40000, quantity=3,
        )

    def order(self, quantity=1):
        return place_order(self.buyer, self.listing, quantity, self.zone)

    def stock(self):
        self.listing.refresh_from_db()
        return self.listing.quantity


class PlaceOrderTests(OrderTestCase):
    def test_default_safe_zones_exist(self):
        self.assertEqual(SafeZone.objects.filter(is_active=True).count(), 4)

    def test_order_reserves_stock_and_copies_price(self):
        order = self.order(quantity=2)
        self.assertEqual(self.stock(), 1)
        self.assertEqual(order.amount, 80000)
        self.assertEqual(order.status, S.PLACED)
        self.assertTrue(order.reference.startswith("CC-"))
        self.assertEqual(order.events.get().to_status, S.PLACED)
        # Editing the listing later doesn't change the order.
        self.listing.price = 99000
        self.listing.save()
        order.refresh_from_db()
        self.assertEqual(order.amount, 80000)

    def test_cannot_buy_more_than_in_stock(self):
        with self.assertRaises(ValidationError):
            self.order(quantity=4)
        self.assertEqual(self.stock(), 3)

    def test_cannot_buy_own_listing(self):
        with self.assertRaises(ValidationError):
            place_order(self.seller, self.listing, 1, self.zone)

    def test_cannot_buy_paused_listing(self):
        self.listing.status = Listing.Status.PAUSED
        self.listing.save()
        with self.assertRaises(ValidationError):
            self.order()

    def test_buy_now_through_the_page(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("orders:place", args=[self.listing.pk]),
                                    {"quantity": 1, "safe_zone": self.zone.pk, "note": "After 4 pm"}, **H)
        order = Order.objects.get()
        self.assertRedirects(response, order.get_absolute_url())
        self.assertEqual(order.buyer_note, "After 4 pm")

    def test_unverified_user_cannot_order(self):
        self.buyer.email_verified = False
        self.buyer.save()
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:place", args=[self.listing.pk]), {"quantity": 1, "safe_zone": self.zone.pk}, **H)
        self.assertFalse(Order.objects.exists())

    def test_listing_page_shows_buy_form(self):
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(self.listing.get_absolute_url(), **H), "Buy now")


class WorkflowTests(OrderTestCase):
    def test_happy_path(self):
        order = self.order()
        workflow.move(order, S.PAID)
        workflow.move(order, S.READY, user=self.seller)
        workflow.move(order, S.APPROVED, user=self.buyer)
        workflow.move(order, S.COMPLETED)
        order.refresh_from_db()
        self.assertEqual(order.status, S.COMPLETED)
        self.assertIsNotNone(order.paid_at)
        self.assertIsNotNone(order.completed_at)
        self.assertEqual(order.events.count(), 5)

    def test_only_system_marks_paid(self):
        order = self.order()
        for person in (self.buyer, self.seller, self.staff):
            with self.assertRaises(PermissionDenied):
                workflow.move(order, S.PAID, user=person)

    def test_buyer_cannot_mark_ready_and_seller_cannot_approve(self):
        order = self.order()
        workflow.move(order, S.PAID)
        with self.assertRaises(PermissionDenied):
            workflow.move(order, S.READY, user=self.buyer)
        workflow.move(order, S.READY, user=self.seller)
        with self.assertRaises(PermissionDenied):
            workflow.move(order, S.APPROVED, user=self.seller)

    def test_illegal_jump_rejected(self):
        order = self.order()
        with self.assertRaises(workflow.TransitionError):
            workflow.move(order, S.APPROVED, user=self.buyer)
        with self.assertRaises(workflow.TransitionError):
            workflow.move(order, S.COMPLETED)

    def test_cancel_needs_reason_and_restores_stock(self):
        order = self.order(quantity=2)
        with self.assertRaises(workflow.TransitionError):
            workflow.move(order, S.CANCELLED, user=self.buyer)
        workflow.move(order, S.CANCELLED, user=self.buyer, reason="Found one cheaper")
        self.assertEqual(self.stock(), 3)
        order.refresh_from_db()
        self.assertEqual(order.closed_reason, "Found one cheaper")

    def test_cannot_cancel_after_payment(self):
        order = self.order()
        workflow.move(order, S.PAID)
        with self.assertRaises(workflow.TransitionError):
            workflow.move(order, S.CANCELLED, user=self.buyer, reason="Changed my mind")

    def test_dispute_resolution_is_staff_only(self):
        order = self.order()
        workflow.move(order, S.PAID)
        workflow.move(order, S.READY, user=self.seller)
        workflow.move(order, S.DISPUTED, user=self.buyer, reason="Pages missing")
        with self.assertRaises(PermissionDenied):
            workflow.move(order, S.REFUNDED, user=self.seller, reason="Fine")
        workflow.move(order, S.REFUNDED, user=self.staff, reason="Upheld: pages missing")
        self.assertEqual(Order.objects.get().status, S.REFUNDED)

    def test_allowed_targets(self):
        order = self.order()
        self.assertEqual(set(workflow.allowed_targets(order, self.buyer)), {S.CANCELLED})
        self.assertEqual(workflow.allowed_targets(order, self.stranger), [])


class OrderPageTests(OrderTestCase):
    def test_buyer_seller_and_staff_can_open_order(self):
        order = self.order()
        for person in (self.buyer, self.seller, self.staff):
            self.client.force_login(person)
            self.assertEqual(self.client.get(order.get_absolute_url(), **H).status_code, 200)

    def test_stranger_gets_404(self):
        order = self.order()
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(order.get_absolute_url(), **H).status_code, 404)
        response = self.client.post(reverse("orders:action", args=[order.reference, "cancel"]), {"reason": "x"}, **H)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Order.objects.get().status, S.PLACED)

    def test_logged_out_redirected(self):
        order = self.order()
        response = self.client.get(order.get_absolute_url(), **H)
        self.assertIn(reverse("login"), response.url)

    def test_buyer_cancels_through_page(self):
        order = self.order()
        self.client.force_login(self.buyer)
        self.client.post(reverse("orders:action", args=[order.reference, "cancel"]), {"reason": "Wrong item"}, **H)
        self.assertEqual(Order.objects.get().status, S.CANCELLED)

    def test_seller_marks_ready_through_page(self):
        order = self.order()
        workflow.move(order, S.PAID)
        self.client.force_login(self.seller)
        self.client.post(reverse("orders:action", args=[order.reference, "ready"]), **H)
        self.assertEqual(Order.objects.get().status, S.READY)

    def test_unknown_action_404(self):
        order = self.order()
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(reverse("orders:action", args=[order.reference, "explode"]), **H).status_code, 404)

    def test_purchases_and_sales_lists(self):
        order = self.order()
        workflow.move(order, S.PAID)
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(reverse("orders:purchases"), **H), order.reference)
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("orders:sales"), **H), order.reference)
        self.assertNotContains(self.client.get(reverse("orders:sales") + "?tab=unpaid", **H), order.reference)
        self.client.force_login(self.stranger)
        self.assertNotContains(self.client.get(reverse("orders:purchases"), **H), order.reference)

    def test_order_event_history_shown(self):
        order = self.order()
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(order.get_absolute_url(), **H), "Awaiting payment")
        self.assertEqual(OrderEvent.objects.count(), 1)


class ReviewTests(OrderTestCase):
    def complete(self):
        order = self.order()
        workflow.move(order, S.PAID)
        workflow.move(order, S.READY, user=self.seller)
        workflow.move(order, S.APPROVED, user=self.buyer)
        workflow.move(order, S.COMPLETED)
        return order

    def review(self, order, person, rating=5, comment="Great"):
        self.client.force_login(person)
        return self.client.post(reverse("orders:review", args=[order.reference]),
                                {"rating": rating, "comment": comment}, **H)

    def test_buyer_rates_seller_once_after_completion(self):
        order = self.complete()
        self.review(order, self.buyer, 4)
        self.review(order, self.buyer, 1)
        from .models import Review
        self.assertEqual(Review.objects.get().rating, 4)
        self.assertEqual(self.seller.rating_summary(), (4.0, 1))

    def test_cannot_review_before_completion(self):
        order = self.order()
        self.review(order, self.buyer)
        from .models import Review
        self.assertFalse(Review.objects.exists())

    def test_seller_and_strangers_cannot_review(self):
        order = self.complete()
        self.assertEqual(self.review(order, self.seller).status_code, 404)
        self.assertEqual(self.review(order, self.stranger).status_code, 404)

    def test_invalid_rating_rejected(self):
        order = self.complete()
        self.review(order, self.buyer, rating=9)
        from .models import Review
        self.assertFalse(Review.objects.exists())

    def test_rating_shown_on_listing(self):
        order = self.complete()
        self.review(order, self.buyer, 5)
        self.assertContains(self.client.get(self.listing.get_absolute_url(), **H), "5.0 from 1 review")
