from django import forms

class InvoiceRequestForm(forms.Form):
    requestor_name = forms.CharField(max_length=100)
    customer = forms.CharField(max_length=100)
    point_of_contact = forms.CharField(max_length=100, required=False)
    remarks = forms.CharField(required=False, widget=forms.Textarea)

class InvoiceItemForm(forms.Form):
    product_name = forms.CharField(max_length=500)
    qty = forms.IntegerField(min_value=1)
    unit_price = forms.DecimalField(min_value=0, decimal_places=2)
    amount = forms.DecimalField(min_value=0, decimal_places=2)