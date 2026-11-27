"""Public pages: the landing page and how CampusCart works."""

from django.views.generic import TemplateView

from catalog.models import Category, Listing


class HomeView(TemplateView):
    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["latest_listings"] = Listing.objects.available().select_related("seller", "category").prefetch_related("photos")[:8]
        context["categories"] = Category.objects.all()
        return context


class HowItWorksView(TemplateView):
    template_name = "core/how_it_works.html"
