# store/models.py
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from django.utils.text import slugify

from accounts.forms import User


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True, blank=True)  # <-- Añade 'blank=True'

    class Meta:
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name

    # 🔑 Nuevo método: Genera el slug automáticamente
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Product(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    sku = models.CharField(max_length=100, unique=True)
    stock = stock = models.PositiveIntegerField(default=0)
    image = models.ImageField(upload_to='products/')
    available = models.BooleanField(default=True)

    category = models.ForeignKey(Category, related_name='products', on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return self.name

    # Nuevo método: Obtiene el precio con el descuento de oferta
    def get_discounted_price(self):
        # Verifica si el producto tiene una oferta activa
        if hasattr(self, 'offer') and self.offer.is_active:
            discount_amount = self.price * (self.offer.discount_percentage / 100)
            return self.price - discount_amount
        return self.price

    # Nuevo método: Verifica si el producto está en oferta
    def on_sale(self):
        return hasattr(self, 'offer') and self.offer.is_active


class Order(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='store_orders')
    customer_email = models.EmailField()
    shipping_address = models.CharField(max_length=255)
    total_paid = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Order #{self.id}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='store_order_items')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f'{self.quantity} of {self.product.name}'


class ShippingAddress(models.Model):
    user = models.ForeignKey(User, related_name='shipping_addresses', on_delete=models.CASCADE)
    full_name = models.CharField(max_length=255)
    street_address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=100)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.full_name}, {self.street_address}, {self.city}, {self.country}"


# Nuevo modelo para las ofertas de productos
class Offer(models.Model):
    product = models.OneToOneField(
        'Product',
        on_delete=models.CASCADE,
        related_name='offer',
        verbose_name="Producto"
    )
    discount_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="Porcentaje de Descuento"
    )
    is_active = models.BooleanField(default=True, verbose_name="Activa")

    def __str__(self):
        return f"Oferta para {self.product.name}"

    class Meta:
        verbose_name = "Oferta de Producto"
        verbose_name_plural = "Ofertas de Productos"


# Nuevo modelo para los cupones de descuento
class Coupon(models.Model):
    code = models.CharField(max_length=50, unique=True, verbose_name="Código")
    valid_from = models.DateTimeField(verbose_name="Válido desde")
    valid_to = models.DateTimeField(verbose_name="Válido hasta")
    discount = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="Descuento (%)"
    )
    active = models.BooleanField(default=True, verbose_name="Activo")
    stripe_coupon_id = models.CharField(max_length=50, blank=True, null=True)

    def is_valid(self):
        now = timezone.now()
        return self.active and self.valid_from <= now <= self.valid_to

    class Meta:
        verbose_name = "Cupón"
        verbose_name_plural = "Cupones"


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='product_images/')

    def __str__(self):
        return f'Image for {self.product.name}'


class Review(models.Model):
    # Relación uno a muchos: Un producto puede tener muchas reseñas
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')

    # Relación uno a muchos: Un usuario puede hacer muchas reseñas
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    # Campos de la reseña
    rating = models.IntegerField(choices=[(i, i) for i in range(1, 6)], default=5)  # 1 a 5 estrellas
    comment = models.TextField()

    # Metadatos
    created_at = models.DateTimeField(auto_now_add=True)
    is_approved = models.BooleanField(default=True)  # Para moderación

    class Meta:
        ordering = ['-created_at']
        # Opcional: Asegura que un usuario solo pueda dejar una reseña por producto
        unique_together = ('product', 'user')

    def __str__(self):
        return f'{self.rating} stars by {self.user.username} for {self.product.name}'