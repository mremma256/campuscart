"""Admin screens for safe zones and orders."""

from django.contrib import admin

from .models import Order, OrderEvent, SafeZone


@admin.register(SafeZone)
class SafeZoneAdmin(admin.ModelAdmin):
    list_display = ["name", "hours", "is_active"]
    list_filter = ["is_active"]


class OrderEventInline(admin.TabularInline):
    model = OrderEvent
    extra = 0
    can_delete = False
    readonly_fields = ["from_status", "to_status", "actor", "note", "created_at"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """Read-only in the admin: status changes must go through the workflow."""

    list_display = ["reference", "title", "buyer", "seller", "amount", "status", "created_at"]
    list_filter = ["status", "safe_zone"]
    search_fields = ["reference", "title", "buyer__email", "seller__email"]
    readonly_fields = [f.name for f in Order._meta.fields]
    inlines = [OrderEventInline]

    def has_add_permission(self, request):
        return False
