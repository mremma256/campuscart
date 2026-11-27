"""Admin screens for the payment ledger (read-only)."""

from django.contrib import admin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["order", "kind", "network", "phone", "amount", "status", "provider", "created_at"]
    list_filter = ["kind", "status", "network", "provider"]
    search_fields = ["order__reference", "phone", "provider_reference"]
    readonly_fields = [f.name for f in Payment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
