from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.validators import validate_email
from django.core.exceptions import ValidationError

from .models import Department

class InvoiceRequestForm(forms.Form):
    customer = forms.CharField(max_length=100)
    point_of_contact = forms.CharField(max_length=100, required=False)
    delivery_address = forms.CharField(required=False, widget=forms.Textarea)
    remarks = forms.CharField(required=False, widget=forms.Textarea)
    cc_emails = forms.CharField(required=False)

    def clean_cc_emails(self):
        raw = self.cleaned_data['cc_emails']
        addresses = [a.strip() for a in raw.split(',') if a.strip()]
        for address in addresses:
            try:
                validate_email(address)
            except ValidationError:
                raise ValidationError(f"'{address}' is not a valid email address.")
        return addresses

class InvoiceItemForm(forms.Form):
    product_name = forms.CharField(max_length=500)
    qty = forms.IntegerField(min_value=1)
    unit_price = forms.DecimalField(min_value=0, decimal_places=2)
    amount = forms.DecimalField(min_value=0, decimal_places=2)

class CustomUserCreationForm(UserCreationForm):
    department = forms.ModelChoiceField(queryset=Department.objects.all(), required=True)
    email = forms.EmailField(required=True)
    full_name = forms.CharField(max_length=100,required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = UserCreationForm.Meta.fields + ('email', 'full_name', 'department')