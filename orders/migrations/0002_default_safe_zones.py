"""Create the campus safe zones used for hand-overs, so every deploy has them."""

from django.db import migrations

ZONES = [
    ("Main gate security desk", "Inside the main gate, beside the security office.", "Open 24 hours"),
    ("University library entrance", "The bench area outside the main library doors.", "8 am to 10 pm"),
    ("Student Guild canteen", "The front tables of the Guild canteen.", "7 am to 9 pm"),
    ("Chapel forecourt", "The open space in front of the university chapel.", "8 am to 6 pm"),
]


def add_zones(apps, schema_editor):
    SafeZone = apps.get_model("orders", "SafeZone")
    for name, description, hours in ZONES:
        SafeZone.objects.get_or_create(name=name, defaults={"description": description, "hours": hours})


class Migration(migrations.Migration):
    dependencies = [("orders", "0001_initial")]
    operations = [migrations.RunPython(add_zones, migrations.RunPython.noop)]
