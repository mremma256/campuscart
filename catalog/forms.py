"""Forms for creating listings (with up to five photos) and filtering the catalogue."""

from django import forms
from django.db import transaction

from .images import prepare_photo
from .models import MAX_PHOTOS, MIN_PRICE, Category, Listing, ListingPhoto

MAX_PHOTO_BYTES = 8 * 1024 * 1024


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    """An image field that accepts several files at once and returns a list."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/*", "multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(item, initial) for item in data if item]
        return [single(data, initial)] if data else []


class PhotoChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, photo):
        return f"Photo {photo.position + 1}"


class CoverChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, photo):
        return f"Photo {photo.position + 1}"


class ListingForm(forms.ModelForm):
    new_photos = MultipleImageField(
        required=False, label="Photos",
        help_text=f"Choose up to {MAX_PHOTOS} photos at once (JPG, PNG or WebP, up to 8 MB each). "
                  "The first is the cover. We shrink them and remove hidden data such as the location they were taken.",
    )
    remove_photos = PhotoChoiceField(queryset=ListingPhoto.objects.none(), required=False,
                                     widget=forms.CheckboxSelectMultiple, label="Remove")
    cover_photo = CoverChoiceField(queryset=ListingPhoto.objects.none(), required=False,
                                   widget=forms.RadioSelect, label="Cover photo", empty_label=None)

    class Meta:
        model = Listing
        fields = ["title", "category", "condition", "price", "quantity", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}
        help_texts = {
            "price": f"Whole shillings, at least {MIN_PRICE:,}.",
            "quantity": "How many you have to sell. Set it to 0 when you run out.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing_photos = list(self.instance.photos.all()) if self.instance.pk else []
        existing = ListingPhoto.objects.filter(pk__in=[p.pk for p in self.existing_photos])
        self.fields["remove_photos"].queryset = existing
        self.fields["cover_photo"].queryset = existing
        if self.existing_photos:
            self.fields["cover_photo"].initial = self.existing_photos[0].pk
        else:
            del self.fields["remove_photos"], self.fields["cover_photo"]

    def clean_new_photos(self):
        files = self.cleaned_data.get("new_photos") or []
        if len(files) > MAX_PHOTOS:
            raise forms.ValidationError(f"Choose at most {MAX_PHOTOS} photos.")
        prepared = []
        for upload in files:
            if upload.size > MAX_PHOTO_BYTES:
                raise forms.ValidationError(f"“{upload.name}” is too large. Use photos under 8 MB.")
            try:
                prepared.append(prepare_photo(upload))
            except (OSError, ValueError):
                raise forms.ValidationError(f"We couldn't read “{upload.name}”. Try a JPG or PNG.")
        return prepared

    def clean(self):
        cleaned = super().clean()
        removed = set(cleaned.get("remove_photos") or [])
        kept = [p for p in self.existing_photos if p not in removed]
        new = cleaned.get("new_photos") or []
        if len(kept) + len(new) > MAX_PHOTOS:
            room = MAX_PHOTOS - len(kept)
            self.add_error("new_photos", f"A listing can have at most {MAX_PHOTOS} photos. "
                           + (f"You can add {room} more." if room > 0 else "Remove one before adding more."))
        cover = cleaned.get("cover_photo")
        if cover is not None and cover in removed:
            self.add_error("cover_photo", "The cover photo can't also be removed. Choose another cover.")
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        listing = super().save(commit=commit)
        if commit:
            self.save_photos(listing)
        return listing

    def save_photos(self, listing):
        """Remove, add and reorder photos. Removed files are deleted from storage after saving."""
        removed = list(self.cleaned_data.get("remove_photos") or [])
        # Work out what stays before deleting: a deleted photo loses its id.
        removed_ids = {photo.pk for photo in removed}
        kept = [p for p in self.existing_photos if p.pk not in removed_ids]
        for photo in removed:
            name, storage = photo.image.name, photo.image.storage
            photo.delete()
            transaction.on_commit(lambda n=name, s=storage: s.delete(n))
        cover = self.cleaned_data.get("cover_photo")
        if cover in kept:
            kept.remove(cover)
            kept.insert(0, cover)
        for upload in self.cleaned_data.get("new_photos") or []:
            photo = ListingPhoto(listing=listing, position=len(kept))
            photo.image.save(upload.name, upload, save=False)
            photo.save()
            kept.append(photo)
        for position, photo in enumerate(kept):
            if photo.position != position:
                ListingPhoto.objects.filter(pk=photo.pk).update(position=position)


class ListingFilterForm(forms.Form):
    SORTS = [
        ("new", "Newest first"),
        ("price_asc", "Price: low to high"),
        ("price_desc", "Price: high to low"),
    ]

    q = forms.CharField(required=False, label="Search", widget=forms.TextInput(attrs={"placeholder": "Search listings"}))
    category = forms.ModelChoiceField(queryset=Category.objects.all(), required=False, empty_label="All categories",
                                      to_field_name="slug")
    condition = forms.ChoiceField(required=False, choices=[("", "Any condition")] + list(Listing.Condition.choices))
    min_price = forms.IntegerField(required=False, min_value=0, label="Min price")
    max_price = forms.IntegerField(required=False, min_value=0, label="Max price")
    sort = forms.ChoiceField(required=False, choices=SORTS)
