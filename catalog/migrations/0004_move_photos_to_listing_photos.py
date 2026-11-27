"""Move each listing's single photo into the new photos table. The files stay where they are."""

from django.db import migrations


def forwards(apps, schema_editor):
    Listing = apps.get_model("catalog", "Listing")
    ListingPhoto = apps.get_model("catalog", "ListingPhoto")
    for listing in Listing.objects.exclude(photo=""):
        ListingPhoto.objects.create(listing=listing, image=listing.photo.name, position=0)


def backwards(apps, schema_editor):
    Listing = apps.get_model("catalog", "Listing")
    ListingPhoto = apps.get_model("catalog", "ListingPhoto")
    for photo in ListingPhoto.objects.filter(position=0):
        Listing.objects.filter(pk=photo.listing_id).update(photo=photo.image.name)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0003_listing_photos")]
    operations = [migrations.RunPython(forwards, backwards)]
