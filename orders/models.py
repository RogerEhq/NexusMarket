from django.db import models
from django.db.models import Sum

from accounts.forms import User
from store.models import Product, ShippingAddress


class Order(models.Model):
    ORDER_STATUS_CHOICES = [
        ('pending', 'Pendiente'),
        ('paid', 'Pagado'),
        ('shipped', 'Enviado'),
        ('delivered', 'Entregado'),
        ('cancelled', 'Cancelado'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='orders_app_orders')

    shipping_address_obj = models.ForeignKey(
        ShippingAddress,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Dirección de Envío Objeto"
    )

    is_paid = models.BooleanField(default=False)
    stripe_session_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    coupon_code = models.CharField(max_length=50, null=True, blank=True)

    first_name = models.CharField(max_length=100, default='Nombre')
    last_name = models.CharField(max_length=100, default='Apellido')
    customer_email = models.EmailField()

    shipping_address = models.TextField()

    city = models.CharField(max_length=100, default='Sin ciudad')
    country = models.CharField(max_length=100, default='Sin país')
    zip_code = models.CharField(max_length=20, blank=True, default='')

    total_paid = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=ORDER_STATUS_CHOICES, default='pending')

    @property
    def total_price(self):
        return self.orderitem_set.aggregate(total=Sum('price'))['total']

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def __str__(self):
        return f"Order #{self.id} by {self.customer_email}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name='items', on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.IntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"