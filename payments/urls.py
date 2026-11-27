"""URLs for checkout and payments."""

from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("orders/<str:reference>/pay/", views.CheckoutView.as_view(), name="checkout"),
    path("payments/<uuid:reference>/", views.PaymentStatusView.as_view(), name="status"),
    path("payments/<uuid:reference>/status.json", views.PaymentStatusJsonView.as_view(), name="status_json"),
    path("payments/<uuid:reference>/simulate/", views.SimulatedApprovalView.as_view(), name="simulate"),
    path("payments/callback/<slug:provider>/", views.provider_callback, name="callback"),
]
