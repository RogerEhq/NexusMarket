from django import forms
from orders.models import Order  # Asegúrate de que este import sea correcto
from store.models import Review  # ASUMO que tienes un modelo Review en store/models.py


class AddToCartForm(forms.Form):
    """
    Formulario básico para añadir un producto al carrito (usado con HTMX).
    """
    product_id = forms.IntegerField(widget=forms.HiddenInput)
    quantity = forms.IntegerField(min_value=1, initial=1)


class CheckoutForm(forms.Form):
    """
    Formulario para capturar los datos de contacto y envío en el checkout.
    """
    first_name = forms.CharField(max_length=100)
    last_name = forms.CharField(max_length=100)
    customer_email = forms.EmailField()
    # Nota: Si usas el modelo ShippingAddress, este formulario podría ser un ModelForm
    # basado en Order, pero por ahora mantendremos los campos directos para la dirección.
    shipping_address = forms.CharField(widget=forms.Textarea)
    city = forms.CharField(max_length=100)
    country = forms.CharField(max_length=100)
    zip_code = forms.CharField(max_length=20, required=False)


class ReviewForm(forms.ModelForm):
    """
    Formulario para que los usuarios dejen una valoración y un comentario.
    """
    # Campo de rating que se manejará visualmente con JS (estrellas)
    rating = forms.IntegerField(
        min_value=1,
        max_value=5,
        widget=forms.HiddenInput(),  # Campo oculto, su valor lo establece JavaScript
        initial=5
    )

    # Campo de comentario
    comment = forms.CharField(
        label="Tu comentario",
        widget=forms.Textarea(attrs={'rows': 4, 'placeholder': 'Escribe aquí tu opinión sobre el producto...'}),
        required=True
    )

    class Meta:
        # ASUMO: Tienes un modelo Review en store/models.py
        model = Review
        fields = ['rating', 'comment']