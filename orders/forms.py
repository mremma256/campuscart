"""Forms for placing an order and giving reasons for order changes."""

from django import forms

from .models import Review, SafeZone


class OrderForm(forms.Form):
    quantity = forms.IntegerField(min_value=1, initial=1)
    safe_zone = forms.ModelChoiceField(
        queryset=SafeZone.objects.filter(is_active=True), label="Meet at",
        empty_label=None, help_text="A busy, supervised place on campus for the hand-over.",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    note = forms.CharField(
        required=False, max_length=255, label="Note for the seller",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. I'm free after 4 pm on weekdays"}),
    )

    def __init__(self, *args, listing=None, **kwargs):
        super().__init__(*args, **kwargs)
        if listing is not None:
            self.fields["quantity"].max_value = listing.quantity
            self.fields["quantity"].widget.attrs["max"] = listing.quantity
            if listing.quantity <= 1:
                self.fields["quantity"].widget = forms.HiddenInput()


class ReasonForm(forms.Form):
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=1000)


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["rating", "comment"]
        widgets = {"rating": forms.RadioSelect, "comment": forms.TextInput(attrs={"class": "form-control",
                   "placeholder": "e.g. Item exactly as described, quick hand-over"})}
        labels = {"comment": "Comment (optional)"}
