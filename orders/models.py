# orders/models.py
from django.db import models
from django.db.models import Sum

from accounts.forms import User
from store.models import Product


class Order(models.Model):
    ORDER_STATUS_CHOICES = [
        ('pending', 'Pendiente'),
        ('paid', 'Pagado'),
        ('shipped', 'Enviado'),
        ('delivered', 'Entregado'),
        ('cancelled', 'Cancelado'),
    ]

    customer = models.ForeignKey('auth.User', on_delete=models.CASCADE, null=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='orders_app_orders')
    first_name = models.CharField(max_length=100, default='Nombre')  # ↔ forms.CharField(max_length=100)
    last_name = models.CharField(max_length=100, default='Apellido')  # ↔ forms.CharField(max_length=100)
    customer_email = models.EmailField()  # ↔ forms.EmailField()
    shipping_address = models.TextField()  # ↔ forms.CharField(widget=forms.Textarea)
    city = models.CharField(max_length=100, default='Sin ciudad')  # ↔ forms.CharField(max_length=100)
    country = models.CharField(max_length=100, default='Sin país')  # ↔ forms.CharField(max_length=100)
    zip_code = models.CharField(max_length=20, blank=True, default='')  # ↔ forms.CharField(max_length=20)
    total_paid = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=ORDER_STATUS_CHOICES, default='pending')

    @property
    def total_price(self):
        return self.orderitem_set.aggregate(total=Sum('price'))['total']

    def __str__(self):
        return f"Order #{self.id} by {self.customer_email}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.IntegerField(default=1)  # ↔ forms.IntegerField(min_value=1, initial=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"
