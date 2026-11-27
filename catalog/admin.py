"""Admin screens for categories and listings."""

from django.contrib import admin

from .models import Category, Listing


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "icon", "position"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ["title", "seller", "category", "condition", "price", "quantity", "status", "created_at"]
    list_filter = ["status", "category", "condition"]
    search_fields = ["title", "description", "seller__email", "seller__shop_name"]
    autocomplete_fields = ["seller"]
