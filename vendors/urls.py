"""URLs for the vendor dashboard and reports."""

from django.urls import path

from . import views

app_name = "vendors"

urlpatterns = [
    path("sell/", views.DashboardView.as_view(), name="dashboard"),
    path("sell/reconciliation/", views.ReconciliationView.as_view(), name="reconciliation"),
    path("sell/reconciliation.csv", views.ReconciliationCsvView.as_view(), name="reconciliation_csv"),
]
