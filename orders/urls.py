"""URLs for orders."""

from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("listings/<int:pk>/order/", views.PlaceOrderView.as_view(), name="place"),
    path("orders/", views.PurchasesView.as_view(), name="purchases"),
    path("orders/<str:reference>/", views.OrderDetailView.as_view(), name="detail"),
    path("orders/<str:reference>/review/", views.ReviewView.as_view(), name="review"),
    path("orders/<str:reference>/<slug:action>/", views.OrderActionView.as_view(), name="action"),
    path("sell/orders/", views.SalesView.as_view(), name="sales"),
]
