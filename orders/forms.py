from django import forms

class AddToCartForm(forms.Form):
    product_id = forms.IntegerField(widget=forms.HiddenInput)
    quantity = forms.IntegerField(min_value=1, initial=1)

class CheckoutForm(forms.Form):
    first_name = forms.CharField(max_length=100)
    last_name = forms.CharField(max_length=100)
    customer_email = forms.EmailField()
    shipping_address = forms.CharField(widget=forms.Textarea)
    city = forms.CharField(max_length=100)
    country = forms.CharField(max_length=100)
    zip_code = forms.CharField(max_length=20)