"""Tests for browsing, searching and managing listings."""

import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User

from .models import Category, Listing

PASSWORD = "Campus-pass-2026"
H = {"HTTP_HOST": "localhost"}

def png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "teal").save(buf, format="PNG")
    return buf.getvalue()


def make_vendor(email="seller@ucu.ac.ug", **extra):
    return User.objects.create_user(email=email, password=PASSWORD, email_verified=True, is_vendor=True,
                                    shop_name=extra.pop("shop_name", "Test Shop"), phone="0770000001", **extra)


def make_listing(seller, **extra):
    data = {"category": Category.objects.get(slug="textbooks"), "title": "Calculus textbook",
            "description": "Stewart, good condition", "price": 50000, "quantity": 1}
    data.update(extra)
    return Listing.objects.create(seller=seller, **data)


class CatalogueBrowseTests(TestCase):
    def setUp(self):
        self.seller = make_vendor()
        self.book = make_listing(self.seller)
        self.laptop = make_listing(self.seller, title="HP laptop", category=Category.objects.get(slug="electronics"),
                                   description="Core i5", price=900000, condition=Listing.Condition.LIKE_NEW)

    def test_default_categories_exist(self):
        self.assertEqual(set(Category.objects.values_list("slug", flat=True)),
                         {"textbooks", "electronics", "hostel-equipment", "other"})

    def test_browse_shows_available_listings(self):
        response = self.client.get(reverse("catalog:list"), **H)
        self.assertContains(response, "Calculus textbook")
        self.assertContains(response, "HP laptop")
        self.assertContains(response, "UGX 900,000")

    def test_search_matches_title_and_description(self):
        response = self.client.get(reverse("catalog:list"), {"q": "core i5"}, **H)
        self.assertContains(response, "HP laptop")
        self.assertNotContains(response, "Calculus textbook")

    def test_filters_by_category_condition_and_price(self):
        url = reverse("catalog:category", args=["electronics"])
        self.assertNotContains(self.client.get(url, **H), "Calculus textbook")
        response = self.client.get(reverse("catalog:list"), {"condition": "LIKE_NEW"}, **H)
        self.assertNotContains(response, "Calculus textbook")
        response = self.client.get(reverse("catalog:list"), {"max_price": 100000}, **H)
        self.assertContains(response, "Calculus textbook")
        self.assertNotContains(response, "HP laptop")

    def test_sorting_by_price(self):
        response = self.client.get(reverse("catalog:list"), {"sort": "price_asc"}, **H)
        self.assertEqual(list(response.context["listings"]), [self.book, self.laptop])

    def test_unknown_category_is_404(self):
        self.assertEqual(self.client.get(reverse("catalog:category", args=["nope"]), **H).status_code, 404)

    def test_paused_and_sold_out_listings_hidden_from_buyers(self):
        self.book.status = Listing.Status.PAUSED
        self.book.save()
        self.laptop.quantity = 0
        self.laptop.save()
        response = self.client.get(reverse("catalog:list"), **H)
        self.assertNotContains(response, "Calculus textbook")
        self.assertNotContains(response, "HP laptop")
        self.assertEqual(self.client.get(self.book.get_absolute_url(), **H).status_code, 404)
        # The seller can still open it.
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(self.book.get_absolute_url(), **H).status_code, 200)

    def test_listing_from_closed_shop_hidden(self):
        self.seller.is_vendor = False
        self.seller.save()
        self.assertFalse(Listing.objects.available().exists())

    def test_home_shows_latest_listings(self):
        self.assertContains(self.client.get(reverse("home"), **H), "HP laptop")


class VendorListingTests(TestCase):
    def setUp(self):
        self.seller = make_vendor()
        self.other = make_vendor(email="other@ucu.ac.ug", shop_name="Other Shop")
        self.tmp_media = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp_media, ignore_errors=True)

    def test_vendor_creates_listing_with_photo(self):
        self.client.force_login(self.seller)
        with override_settings(MEDIA_ROOT=self.tmp_media):
            response = self.client.post(reverse("catalog:create"), {
                "title": "Kettle", "category": Category.objects.get(slug="hostel-equipment").pk,
                "condition": "GOOD", "price": 30000, "quantity": 1, "description": "1.7 litres",
                "new_photos": SimpleUploadedFile("kettle.png", png_bytes(), content_type="image/png"),
            }, **H)
        listing = Listing.objects.get(title="Kettle")
        self.assertRedirects(response, listing.get_absolute_url())
        self.assertEqual(listing.seller, self.seller)
        self.assertTrue(listing.cover.image.name.startswith("listings/"))

    def test_price_below_minimum_rejected(self):
        self.client.force_login(self.seller)
        response = self.client.post(reverse("catalog:create"), {
            "title": "Pen", "category": Category.objects.get(slug="other").pk, "condition": "NEW",
            "price": 100, "quantity": 1, "description": "Blue pen",
        }, **H)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Listing.objects.exists())

    def test_non_vendor_sent_to_open_shop(self):
        buyer = User.objects.create_user(email="buyer@ucu.ac.ug", password=PASSWORD, email_verified=True)
        self.client.force_login(buyer)
        self.assertRedirects(self.client.get(reverse("catalog:create"), **H), reverse("accounts:shop"))

    def test_logged_out_user_sent_to_login(self):
        response = self.client.get(reverse("catalog:my_listings"), **H)
        self.assertIn(reverse("login"), response.url)

    def test_vendor_cannot_edit_or_pause_another_vendors_listing(self):
        listing = make_listing(self.other)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse("catalog:edit", args=[listing.pk]), **H).status_code, 404)
        self.assertEqual(self.client.post(reverse("catalog:toggle", args=[listing.pk]), **H).status_code, 404)
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.ACTIVE)

    def test_pause_and_reactivate(self):
        listing = make_listing(self.seller)
        self.client.force_login(self.seller)
        self.client.post(reverse("catalog:toggle", args=[listing.pk]), **H)
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.PAUSED)
        self.client.post(reverse("catalog:toggle", args=[listing.pk]), **H)
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.ACTIVE)

    def test_restock_through_edit(self):
        listing = make_listing(self.seller, quantity=0)
        self.client.force_login(self.seller)
        self.client.post(reverse("catalog:edit", args=[listing.pk]), {
            "title": listing.title, "category": listing.category.pk, "condition": listing.condition,
            "price": listing.price, "quantity": 4, "description": listing.description,
        }, **H)
        listing.refresh_from_db()
        self.assertEqual(listing.quantity, 4)

    def test_my_listings_only_shows_own(self):
        make_listing(self.seller, title="Mine")
        make_listing(self.other, title="Theirs")
        self.client.force_login(self.seller)
        response = self.client.get(reverse("catalog:my_listings"), **H)
        self.assertContains(response, "Mine")
        self.assertNotContains(response, "Theirs")


class SeedDemoTests(TestCase):
    def test_seed_is_repeatable(self):
        call_command("seed_demo", verbosity=0)
        call_command("seed_demo", verbosity=0)
        self.assertEqual(User.objects.filter(email="seller@ucu.ac.ug").count(), 1)
        self.assertEqual(Listing.objects.count(), 12)
        self.assertTrue(Listing.objects.available().exists())
        from orders.models import Order
        self.assertEqual(sorted(Order.objects.filter(buyer__email="buyer@ucu.ac.ug").values_list("status", flat=True)),
                         sorted(["COMPLETED", "READY", "PAID", "PLACED", "DISPUTED"]))
