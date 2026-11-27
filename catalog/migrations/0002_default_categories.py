"""Create the categories students trade most, so every deploy has them."""

from django.db import migrations

CATEGORIES = [
    ("Textbooks", "textbooks", "book", "Course texts, revision guides and study materials.", 1),
    ("Laptops and electronics", "electronics", "laptop", "Laptops, phones, chargers and accessories.", 2),
    ("Hostel equipment", "hostel-equipment", "house-door", "Mattresses, kettles, fans and furniture.", 3),
    ("Other", "other", "bag", "Anything else students buy and sell.", 4),
]


def add_categories(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    for name, slug, icon, description, position in CATEGORIES:
        Category.objects.get_or_create(slug=slug, defaults={
            "name": name, "icon": icon, "description": description, "position": position,
        })


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]
    operations = [migrations.RunPython(add_categories, migrations.RunPython.noop)]
