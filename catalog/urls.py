"""URLs for browsing the catalogue and managing listings."""

from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("listings/", views.ListingListView.as_view(), name="list"),
    path("listings/category/<slug:slug>/", views.ListingListView.as_view(), name="category"),
    path("listings/<int:pk>/", views.ListingDetailView.as_view(), name="detail"),
    path("sell/listings/", views.MyListingsView.as_view(), name="my_listings"),
    path("sell/listings/new/", views.ListingCreateView.as_view(), name="create"),
    path("sell/listings/<int:pk>/edit/", views.ListingUpdateView.as_view(), name="edit"),
    path("sell/listings/<int:pk>/toggle/", views.ListingToggleView.as_view(), name="toggle"),
]
