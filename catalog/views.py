"""Browse the catalogue, and let vendors manage their own listings."""

from django.contrib import messages
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from accounts.mixins import VendorRequiredMixin

from .forms import ListingFilterForm, ListingForm
from .models import MAX_PHOTOS, Category, Listing

ORDERING = {"new": "-created_at", "price_asc": "price", "price_desc": "-price"}


class ListingListView(ListView):
    """Public catalogue with search, filters and sorting."""

    template_name = "catalog/listing_list.html"
    context_object_name = "listings"
    paginate_by = 12

    def get_category(self):
        slug = self.kwargs.get("slug")
        return get_object_or_404(Category, slug=slug) if slug else None

    def get_queryset(self):
        self.category = self.get_category()
        data = self.request.GET.copy()
        if self.category:
            data["category"] = self.category.slug
        self.filter_form = ListingFilterForm(data)
        qs = Listing.objects.available().select_related("seller", "category").prefetch_related("photos")
        if not self.filter_form.is_valid():
            return qs
        f = self.filter_form.cleaned_data
        if f["q"]:
            for word in f["q"].split():
                qs = qs.filter(Q(title__icontains=word) | Q(description__icontains=word)
                               | Q(category__name__icontains=word))
        if f["category"]:
            qs = qs.filter(category=f["category"])
        if f["condition"]:
            qs = qs.filter(condition=f["condition"])
        if f["min_price"] is not None:
            qs = qs.filter(price__gte=f["min_price"])
        if f["max_price"] is not None:
            qs = qs.filter(price__lte=f["max_price"])
        return qs.order_by(ORDERING.get(f["sort"] or "new", "-created_at"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        context["category"] = self.category
        context["categories"] = Category.objects.all()
        query = self.request.GET.copy()
        query.pop("page", None)
        context["querystring"] = query.urlencode()
        return context


class ListingDetailView(DetailView):
    """A listing page. Paused or sold-out listings are only shown to their seller and staff."""

    template_name = "catalog/listing_detail.html"
    context_object_name = "listing"
    queryset = Listing.objects.select_related("seller", "category").prefetch_related("photos")

    def get_object(self, queryset=None):
        listing = super().get_object(queryset)
        user = self.request.user
        if not listing.is_available and not (user.is_authenticated and (user == listing.seller or user.is_staff)):
            raise Http404("This listing is no longer available.")
        return listing

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        listing = self.object
        context["is_owner"] = self.request.user == listing.seller
        context["seller_rating"], context["seller_reviews"] = listing.seller.rating_summary()
        if listing.is_available:
            from orders.forms import OrderForm
            context["order_form"] = OrderForm(listing=listing)
        context["more_from_seller"] = (Listing.objects.available().filter(seller=listing.seller)
                                       .exclude(pk=listing.pk).prefetch_related("photos")[:4])
        return context


class MyListingsView(VendorRequiredMixin, ListView):
    template_name = "catalog/my_listings.html"
    context_object_name = "listings"
    paginate_by = 20

    def get_queryset(self):
        return Listing.objects.filter(seller=self.request.user).select_related("category").prefetch_related("photos")


class PhotoLimitMixin:
    def get_context_data(self, **kwargs):
        return super().get_context_data(max_photos=MAX_PHOTOS, **kwargs)


class ListingCreateView(PhotoLimitMixin, VendorRequiredMixin, CreateView):
    form_class = ListingForm
    template_name = "catalog/listing_form.html"

    def form_valid(self, form):
        form.instance.seller = self.request.user
        messages.success(self.request, f"“{form.instance.title}” is now listed.")
        return super().form_valid(form)


class OwnListingMixin(VendorRequiredMixin):
    """Vendors may only change their own listings."""

    def get_queryset(self):
        return Listing.objects.filter(seller=self.request.user)


class ListingUpdateView(PhotoLimitMixin, OwnListingMixin, UpdateView):
    form_class = ListingForm
    template_name = "catalog/listing_form.html"
    success_url = reverse_lazy("catalog:my_listings")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"“{form.instance.title}” has been updated.")
        return response


class ListingToggleView(OwnListingMixin, View):
    """Pause a listing (hide it from buyers) or make it active again."""

    def post(self, request, pk):
        listing = get_object_or_404(self.get_queryset(), pk=pk)
        if listing.status == Listing.Status.ACTIVE:
            listing.status = Listing.Status.PAUSED
            messages.info(request, f"“{listing.title}” is paused and hidden from buyers.")
        else:
            listing.status = Listing.Status.ACTIVE
            messages.success(request, f"“{listing.title}” is active again.")
        listing.save(update_fields=["status", "updated_at"])
        return redirect("catalog:my_listings")
