"""The checkout form: choose a network and the number to pay from."""

from django import forms

from accounts.validators import detect_network, normalise_phone

from .models import Network


class CheckoutForm(forms.Form):
    network = forms.ChoiceField(choices=Network.choices, widget=forms.RadioSelect, label="Pay with")
    phone = forms.CharField(label="Mobile money number", max_length=16,
                            widget=forms.TextInput(attrs={"class": "form-control", "inputmode": "tel",
                                                          "placeholder": "e.g. 0772 123456"}))

    def clean(self):
        cleaned = super().clean()
        phone, network = cleaned.get("phone"), cleaned.get("network")
        if phone:
            try:
                phone = normalise_phone(phone)
            except forms.ValidationError as exc:
                self.add_error("phone", exc)
                return cleaned
            cleaned["phone"] = phone
            actual = detect_network(phone)
            if network and actual and actual != network:
                label = dict(Network.choices)[actual]
                self.add_error("phone", f"That looks like an {label} number. Choose {label} or use another number.")
        return cleaned


class SimulatedApprovalForm(forms.Form):
    pin = forms.CharField(max_length=5, required=False,
                          widget=forms.PasswordInput(attrs={"inputmode": "numeric", "autocomplete": "off"}))
    decision = forms.ChoiceField(choices=[("approve", "Approve"), ("decline", "Decline")])
