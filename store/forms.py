# store/forms.py
from django import forms
from .models import ShippingAddress, Review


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


class ReviewForm(forms.ModelForm):
    # Hacemos el campo de comentario y rating obligatorios
    comment = forms.CharField(widget=forms.Textarea(attrs={'rows': 4}), required=True)
    rating = forms.IntegerField(
        widget=forms.HiddenInput(),
        required=True
    )

    class Meta:
        model = Review
        fields = ['rating', 'comment']
