"""Load sample users and listings for the demo. Safe to run again: it never duplicates."""

import importlib
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from catalog.models import Category, Listing, ListingPhoto
from core.demo_images import cover_image
from orders import workflow
from orders.models import Order, OrderEvent, Review, SafeZone
from orders.services import place_order
from payments import services as pay
from payments.models import Payment

DEMO_PASSWORD = "cart12345"

# Fictional people. Phone numbers are sample values only.
USERS = [
    # email, first, last, phone, residence, is_vendor, shop name, shop description, is_staff
    ("buyer@ucu.ac.ug", "Grace", "Namutebi", "0770000101", "Nsibambi Hall", False, "", "", False),
    ("seller@ucu.ac.ug", "Brian", "Okello", "0770000102", "Tucker Hall", True, "Brian's Book Corner",
     "Second-hand course texts for BSIT, BBA and Education students.", False),
    ("techseller@ucu.ac.ug", "Sarah", "Atim", "0750000103", "Mukono town hostel", True, "Atim Gadgets",
     "Tested laptops, phones and accessories. Everything checked before sale.", False),
    ("hostelseller@ucu.ac.ug", "David", "Mugisha", "0750000104", "Kinyama hostel", True, "Moving-Out Sale",
     "Final-year student selling hostel kit before graduation.", False),
    ("buyer2@ucu.ac.ug", "Isaac", "Ssempala", "0750000105", "Bishop Tucker Hall", False, "", "", False),
    ("admin@ucu.ac.ug", "Campus", "Admin", "0770000100", "", False, "", "", True),
]

LISTINGS = [
    # seller email, category slug, title, condition, price, quantity, description
    ("seller@ucu.ac.ug", "textbooks", "Database System Concepts (7th edition)", "GOOD", 45000, 2,
     "Silberschatz, Korth and Sudarshan. Used for Database Systems I and II. Light pencil notes in chapter 3."),
    ("seller@ucu.ac.ug", "textbooks", "Calculus: Early Transcendentals", "LIKE_NEW", 60000, 1,
     "Stewart, 8th edition. Barely used, no highlighting."),
    ("seller@ucu.ac.ug", "textbooks", "Principles of Marketing", "FAIR", 25000, 3,
     "Kotler and Armstrong. Cover worn but all pages intact. Good for BBA year 1."),
    ("seller@ucu.ac.ug", "textbooks", "Introduction to Algorithms", "GOOD", 70000, 1,
     "CLRS 3rd edition. Essential for Data Structures and Algorithms."),
    ("techseller@ucu.ac.ug", "electronics", "HP EliteBook 840 G3 laptop", "GOOD", 950000, 1,
     "Core i5, 8 GB RAM, 256 GB SSD, Windows 11. Battery lasts about 4 hours. Charger included."),
    ("techseller@ucu.ac.ug", "electronics", "Lenovo ThinkPad T470", "LIKE_NEW", 1100000, 1,
     "Core i5 7th gen, 8 GB RAM, 512 GB SSD. Backlit keyboard. Comes with a laptop bag."),
    ("techseller@ucu.ac.ug", "electronics", "65 W USB-C laptop charger", "NEW", 55000, 5,
     "Universal USB-C charger for HP, Lenovo and Dell laptops. Still in the box."),
    ("techseller@ucu.ac.ug", "electronics", "Scientific calculator (Casio fx-991ES)", "GOOD", 35000, 2,
     "Works perfectly. Allowed in UCU exams."),
    ("hostelseller@ucu.ac.ug", "hostel-equipment", "4-inch foam mattress (single)", "GOOD", 80000, 1,
     "Clean, no tears, used for one year. Fits standard hostel beds."),
    ("hostelseller@ucu.ac.ug", "hostel-equipment", "Electric kettle 1.7 L", "LIKE_NEW", 30000, 1,
     "Stainless steel, boils fast. Used for one semester."),
    ("hostelseller@ucu.ac.ug", "hostel-equipment", "Standing fan", "GOOD", 65000, 1,
     "Three speeds, oscillates. Perfect for hot afternoons."),
    ("hostelseller@ucu.ac.ug", "other", "Graduation gown hire set", "GOOD", 40000, 2,
     "Gown and hood for the next graduation. Dry-cleaned."),
]


class Command(BaseCommand):
    help = "Create demo users and listings. Every demo password is %s." % DEMO_PASSWORD

    @transaction.atomic
    def handle(self, *args, **options):
        # Categories and safe zones normally come from migrations; restore them after a database flush.
        importlib.import_module("catalog.migrations.0002_default_categories").add_categories(apps, None)
        importlib.import_module("orders.migrations.0002_default_safe_zones").add_zones(apps, None)

        users = {}
        for email, first, last, phone, residence, vendor, shop, about, staff in USERS:
            user, created = User.objects.get_or_create(email=email, defaults={
                "first_name": first, "last_name": last, "phone": phone, "residence": residence,
                "email_verified": True, "is_vendor": vendor, "shop_name": shop, "shop_description": about,
                "is_staff": staff, "is_superuser": staff,
            })
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            users[email] = user

        categories = {c.slug: c for c in Category.objects.all()}
        made = 0
        for email, slug, title, condition, price, quantity, description in LISTINGS:
            _, created = Listing.objects.get_or_create(seller=users[email], title=title, defaults={
                "category": categories[slug], "condition": condition, "price": price,
                "quantity": quantity, "description": description,
            })
            made += created

        self.add_cover_images()
        orders = self.seed_orders(users) + self.seed_sales_history(users)

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {len(users)} users, {made} new listings, {orders} new orders. "
            f"Password for every demo user: {DEMO_PASSWORD}"
        ))

    # Extra demo photos (shown in the listing gallery) for a few listings.
    GALLERY = {
        "HP EliteBook 840 G3 laptop": ["Keyboard and screen", "Ports and charger", "Underside and battery"],
        "Lenovo ThinkPad T470": ["Open, showing the keyboard", "Laptop bag included"],
        "4-inch foam mattress (single)": ["Side view, 4 inches thick"],
        "Database System Concepts (7th edition)": ["Inside pages, light pencil notes", "Back cover"],
    }

    def add_cover_images(self):
        """Give demo listings generated photos: a cover, plus a few extra for some (stored in R2 when configured).

        Skipped where uploads can't be shown (production without R2), to avoid broken images.
        Only missing photos are added, so running the seed again changes nothing.
        """
        if not settings.UPLOADS_ARE_SERVED:
            return
        demo_sellers = [email for email, *_rest in USERS]
        for listing in Listing.objects.filter(seller__email__in=demo_sellers).select_related("category"):
            captions = ["CampusCart demo listing \u00b7 sample image"] + [
                f"{text} \u00b7 sample image" for text in self.GALLERY.get(listing.title, [])]
            have = listing.photos.count()
            for position in range(have, len(captions)):
                image = cover_image(listing.title, listing.category.slug, listing.category.name, captions[position])
                photo = ListingPhoto(listing=listing, position=position)
                photo.image.save(image.name, image, save=True)

    @staticmethod
    def pay(order, network, phone):
        """Pay for an order through the simulated phone, without the waiting."""
        payment = pay.start_collection(order, network, phone)
        pay.submit_pin(payment, "1234")
        return pay.settle_now(payment)

    def seed_orders(self, users):
        """One order at each interesting stage, bought by the demo buyer. Only created once."""
        buyer, admin = users["buyer@ucu.ac.ug"], users["admin@ucu.ac.ug"]
        if Order.objects.filter(buyer=buyer).exists():
            return 0
        zone = SafeZone.objects.filter(is_active=True).first()
        S = Order.Status

        def buy(title, stage):
            listing = Listing.objects.get(title=title)
            order = place_order(buyer, listing, 1, zone, note="Any weekday after 4 pm works for me.")
            if stage == S.PLACED:
                return order
            self.pay(order, "MTN", buyer.phone)
            if stage == S.PAID:
                return order
            workflow.move(order, S.READY, user=listing.seller)
            if stage == S.READY:
                return order
            if stage == S.DISPUTED:
                workflow.move(order, S.DISPUTED, user=buyer,
                              reason="The fan only works on the lowest speed. The listing said three speeds.")
                return order
            pay.settle_now(pay.approve_order(order, buyer))
            return order

        buy("Calculus: Early Transcendentals", S.COMPLETED)
        buy("Electric kettle 1.7 L", S.READY)
        buy("65 W USB-C laptop charger", S.PAID)
        buy("Principles of Marketing", S.PLACED)
        buy("Standing fan", S.DISPUTED)
        return 5

    # (days ago, listing title) for completed sales, so vendor dashboards have a history.
    HISTORY = [
        (13, "Principles of Marketing"), (12, "Scientific calculator (Casio fx-991ES)"),
        (11, "65 W USB-C laptop charger"), (9, "Database System Concepts (7th edition)"),
        (8, "65 W USB-C laptop charger"), (6, "Introduction to Algorithms"),
        (5, "Scientific calculator (Casio fx-991ES)"), (4, "Principles of Marketing"),
        (3, "65 W USB-C laptop charger"), (2, "Database System Concepts (7th edition)"),
        (1, "65 W USB-C laptop charger"), (1, "Graduation gown hire set"),
    ]

    def seed_sales_history(self, users):
        """Completed, backdated sales by a second buyer. Only created once."""
        buyer = users["buyer2@ucu.ac.ug"]
        if Order.objects.filter(buyer=buyer).exists():
            return 0
        zone = SafeZone.objects.filter(is_active=True).last()
        now = timezone.now()
        ratings = [5, 4, 5, 5, 4, 5, 3, 5, 4, 5, 5, 4]
        comments = ["Exactly as described.", "Quick, friendly hand-over.", "", "Great condition, thank you!", "",
                    "Arrived on time at the library.", "A bit more worn than the photos.", "", "Would buy again.",
                    "", "Very honest seller.", ""]
        for i, (days_ago, title) in enumerate(self.HISTORY):
            listing = Listing.objects.get(title=title)
            # Restock first so the history doesn't use up the stock shown in the demo.
            Listing.objects.filter(pk=listing.pk).update(quantity=listing.quantity + 1)
            listing.refresh_from_db()
            order = place_order(buyer, listing, 1, zone)
            self.pay(order, "AIRTEL", buyer.phone)
            workflow.move(order, Order.Status.READY, user=listing.seller)
            pay.settle_now(pay.approve_order(order, buyer))
            placed = now - timedelta(days=days_ago, hours=6)
            Order.objects.filter(pk=order.pk).update(
                created_at=placed, paid_at=placed + timedelta(minutes=5), ready_at=placed + timedelta(hours=2),
                approved_at=placed + timedelta(hours=4), completed_at=placed + timedelta(hours=4, minutes=1),
            )
            for i, event in enumerate(order.events.all()):
                OrderEvent.objects.filter(pk=event.pk).update(created_at=placed + timedelta(hours=i))
            for payment in order.payments.all():
                when = placed + (timedelta(minutes=5) if payment.kind == Payment.Kind.COLLECTION
                                 else timedelta(hours=4, minutes=1))
                Payment.objects.filter(pk=payment.pk).update(created_at=when, completed_at=when)
            Review.objects.create(order=order, seller=listing.seller, rating=ratings[i], comment=comments[i])
        return len(self.HISTORY)
