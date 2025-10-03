# store/forms.py
from django import forms
from .models import ShippingAddress

class ShippingAddressForm(forms.ModelForm):
    class Meta:
        model = ShippingAddress
        fields = ['full_name', 'street_address', 'city','postal_code', 'country']
        labels = {
            'full_name': 'Nombre Completo',
            'street_address': 'Dirección',
            'city': 'Ciudad',
            'postal_code': 'Código Postal',
            'country': 'País',
        }