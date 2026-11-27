"""URLs for the public pages."""

from django.urls import path

from . import staff_views, views

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("how-it-works/", views.HowItWorksView.as_view(), name="how_it_works"),
    path("manage/disputes/", staff_views.DisputeQueueView.as_view(), name="manage_disputes"),
    path("manage/ledger/", staff_views.LedgerView.as_view(), name="manage_ledger"),
]
