"""Tests for photo storage on Cloudflare R2, listing photos (up to five) and the demo images."""

import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from accounts.models import User
from catalog.images import prepare_photo
from catalog.models import Category, Listing, ListingPhoto
from config.storage import r2_storage

H = {"HTTP_HOST": "localhost"}
R2_ENV = {"R2_ACCOUNT_ID": "abc123", "R2_BUCKET": "campuscart-media",
          "R2_ACCESS_KEY_ID": "key", "R2_SECRET_ACCESS_KEY": "secret"}


def photo_upload(size=(3000, 2000), mode="RGB", fmt="JPEG", exif=True, name="phone.jpg"):
    image = Image.new(mode, size, "teal")
    buffer = io.BytesIO()
    kwargs = {}
    if exif:
        data = Image.Exif()
        data[0x010F] = "PhoneMaker"  # Make
        data[0x8825] = {2: (0.0, 21.0, 0.0)}  # GPS latitude
        kwargs["exif"] = data
    image.save(buffer, format=fmt, **kwargs)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


class R2SettingsTests(TestCase):
    def test_not_configured_without_keys(self):
        self.assertIsNone(r2_storage({}))
        self.assertIsNone(r2_storage({**R2_ENV, "R2_SECRET_ACCESS_KEY": ""}))

    def test_private_bucket_uses_signed_links(self):
        config = r2_storage(R2_ENV)
        options = config["OPTIONS"]
        self.assertEqual(config["BACKEND"], "storages.backends.s3.S3Storage")
        self.assertEqual(options["endpoint_url"], "https://abc123.r2.cloudflarestorage.com")
        self.assertEqual(options["region_name"], "auto")
        self.assertTrue(options["querystring_auth"])
        self.assertNotIn("custom_domain", options)
        self.assertFalse(options["file_overwrite"])

    def test_public_domain_gives_plain_links(self):
        options = r2_storage({**R2_ENV, "R2_PUBLIC_DOMAIN": "https://campuscart-media.treez.tech/"})["OPTIONS"]
        self.assertEqual(options["custom_domain"], "campuscart-media.treez.tech")
        self.assertFalse(options["querystring_auth"])

    def test_signed_url_points_at_r2(self):
        from storages.backends.s3 import S3Storage
        url = S3Storage(**r2_storage(R2_ENV)["OPTIONS"]).url("listings/2026/11/x.jpg")
        self.assertTrue(url.startswith("https://abc123.r2.cloudflarestorage.com/campuscart-media/listings/"))
        self.assertIn("X-Amz-Signature", url)


class PhotoPreparationTests(TestCase):
    def test_large_photo_resized_and_metadata_removed(self):
        prepared = prepare_photo(photo_upload())
        with Image.open(prepared) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(max(image.size), 1600)
            self.assertEqual(len(image.getexif()), 0)
        self.assertTrue(prepared.name.endswith(".jpg"))
        self.assertNotIn("phone", prepared.name)

    def test_transparent_png_becomes_jpeg(self):
        prepared = prepare_photo(photo_upload(size=(400, 300), mode="RGBA", fmt="PNG", exif=False, name="x.png"))
        with Image.open(prepared) as image:
            self.assertEqual((image.format, image.mode, image.size), ("JPEG", "RGB", (400, 300)))


class ListingPhotoTests(TestCase):
    """Uploading up to five photos at once, removing them and choosing the cover."""

    def setUp(self):
        self.seller = User.objects.create_user(email="seller@ucu.ac.ug", password="x", email_verified=True,
                                               is_vendor=True, shop_name="Shop", phone="0770000001")
        self.client.force_login(self.seller)
        self.category = Category.objects.get(slug="electronics")

    def post(self, url, photos=(), **extra):
        data = {"title": "Laptop", "category": self.category.pk, "condition": "GOOD", "price": 500000,
                "quantity": 1, "description": "Core i5", **extra}
        if photos:
            data["new_photos"] = list(photos)
        return self.client.post(url, data, **H)

    def create(self, count):
        self.post(reverse("catalog:create"), [photo_upload(size=(800 + i, 600), exif=False) for i in range(count)])
        return Listing.objects.get()

    def edit(self, listing, photos=(), **extra):
        return self.post(reverse("catalog:edit", args=[listing.pk]), photos, **extra)

    def test_three_photos_uploaded_at_once(self):
        listing = self.create(3)
        self.assertEqual(list(listing.photos.values_list("position", flat=True)), [0, 1, 2])
        self.assertEqual(listing.cover, listing.photos.first())

    def test_uploaded_photos_are_cleaned_before_storage(self):
        self.post(reverse("catalog:create"), [photo_upload()])
        photo = Listing.objects.get().cover
        self.assertTrue(photo.image.name.startswith("listings/"))
        with photo.image.open() as f, Image.open(f) as image:
            self.assertEqual(max(image.size), 1600)
            self.assertEqual(len(image.getexif()), 0)

    def test_more_than_five_photos_rejected(self):
        response = self.post(reverse("catalog:create"), [photo_upload(size=(300, 200), exif=False) for _ in range(6)])
        self.assertContains(response, "at most 5 photos")
        self.assertFalse(Listing.objects.exists())

    def test_total_limit_counts_existing_photos(self):
        listing = self.create(4)
        response = self.edit(listing, [photo_upload(size=(300, 200), exif=False) for _ in range(2)])
        self.assertContains(response, "You can add 1 more")
        self.assertEqual(listing.photos.count(), 4)

    def test_remove_and_add_in_one_edit(self):
        listing = self.create(5)
        first, second = listing.photos.all()[:2]
        with self.captureOnCommitCallbacks(execute=True):
            self.edit(listing, [photo_upload(size=(300, 200), exif=False)], remove_photos=[second.pk],
                      cover_photo=first.pk)
        self.assertEqual(listing.photos.count(), 5)
        self.assertFalse(listing.photos.filter(pk=second.pk).exists())
        self.assertFalse(second.image.storage.exists(second.image.name))
        self.assertEqual(list(listing.photos.values_list("position", flat=True)), [0, 1, 2, 3, 4])

    def test_choose_a_different_cover(self):
        listing = self.create(3)
        third = listing.photos.all()[2]
        self.edit(listing, cover_photo=third.pk)
        self.assertEqual(Listing.objects.get().cover, third)

    def test_cover_cannot_also_be_removed(self):
        listing = self.create(2)
        cover = listing.cover
        response = self.edit(listing, cover_photo=cover.pk, remove_photos=[cover.pk])
        self.assertContains(response, "also be removed")
        self.assertTrue(listing.photos.filter(pk=cover.pk).exists())

    def test_editing_without_new_photos_keeps_them(self):
        listing = self.create(2)
        names = list(listing.photos.values_list("image", flat=True))
        self.edit(listing, price=450000, cover_photo=listing.cover.pk)
        listing.refresh_from_db()
        self.assertEqual((list(listing.photos.values_list("image", flat=True)), listing.price), (names, 450000))

    def test_not_an_image_is_rejected(self):
        bad = SimpleUploadedFile("x.jpg", b"not a picture", content_type="image/jpeg")
        response = self.post(reverse("catalog:create"), [bad])
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Listing.objects.exists())

    def test_cannot_remove_another_vendors_photo(self):
        theirs = self.create(1)
        other = User.objects.create_user(email="other@ucu.ac.ug", password="x", email_verified=True,
                                         is_vendor=True, shop_name="Other", phone="0770000002")
        self.client.force_login(other)
        response = self.edit(theirs, remove_photos=[theirs.cover.pk])
        self.assertEqual(response.status_code, 404)
        self.assertEqual(theirs.photos.count(), 1)

    def test_gallery_and_card_show_all_photos(self):
        listing = self.create(3)
        page = self.client.get(listing.get_absolute_url(), **H).content.decode()
        self.assertEqual(page.count('class="carousel-item'), 3)
        self.assertIn("Show photo 3", page)
        self.assertIn("bi-images", self.client.get(reverse("catalog:list"), **H).content.decode())


class DemoCoverTests(TestCase):
    def test_seed_adds_covers_and_gallery_photos_once(self):
        call_command("seed_demo", verbosity=0)
        self.assertFalse(Listing.objects.filter(photos__isnull=True).exists())
        self.assertEqual(Listing.objects.get(title="HP EliteBook 840 G3 laptop").photos.count(), 4)
        names = set(ListingPhoto.objects.values_list("image", flat=True))
        call_command("seed_demo", verbosity=0)
        self.assertEqual(set(ListingPhoto.objects.values_list("image", flat=True)), names)
