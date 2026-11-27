"""Admin screens for CampusCart users."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "email_verified", "is_vendor", "shop_name", "is_staff"]
    list_filter = ["email_verified", "is_vendor", "is_staff", "is_active"]
    search_fields = ["email", "first_name", "last_name", "shop_name", "phone"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal details", {"fields": ("first_name", "last_name", "phone", "student_number", "residence")}),
        ("Verification", {"fields": ("email_verified",)}),
        ("Shop", {"fields": ("is_vendor", "shop_name", "shop_description")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),)
