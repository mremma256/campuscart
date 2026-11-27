"""Forms for signing up, editing a profile and opening a shop."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm

from .models import User
from .validators import normalise_phone


class SignUpForm(BaseUserCreationForm):
    """Register with a university email address."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone", "student_number", "residence"]
        help_texts = {"email": "Must end in @ucu.ac.ug. We'll send a confirmation link."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["phone"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try signing in.")
        return email

    def clean_phone(self):
        return normalise_phone(self.cleaned_data["phone"])


class EmailLoginForm(AuthenticationForm):
    """Sign in with a university email address."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "University email"
        self.fields["username"].widget.attrs.update({"autofocus": True, "placeholder": "you@ucu.ac.ug"})

    def clean_username(self):
        return (self.cleaned_data.get("username") or "").lower()


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "phone", "student_number", "residence"]

    def clean_phone(self):
        phone = self.cleaned_data["phone"]
        return normalise_phone(phone) if phone else phone


class ShopForm(forms.ModelForm):
    """Open or edit a vendor shop. Payouts go to the user's mobile money number."""

    class Meta:
        model = User
        fields = ["shop_name", "shop_description", "phone"]
        labels = {"phone": "Payout mobile money number"}
        widgets = {"shop_description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["shop_name"].required = True
        self.fields["phone"].required = True

    def clean_phone(self):
        return normalise_phone(self.cleaned_data["phone"])
