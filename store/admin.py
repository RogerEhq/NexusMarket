from django.contrib import admin
from .models import Category, Product, Order, OrderItem, ShippingAddress, Offer, Coupon, ProductImage
from django.utils.safestring import mark_safe
from decimal import Decimal

# Inline para las ofertas de productos
# Permite gestionar ofertas directamente desde la página de edición de un producto
class OfferInline(admin.StackedInline):
    model = Offer
    can_delete = True
    verbose_name_plural = 'Oferta de Producto'
    fields = ['discount_percentage', 'is_active']
    extra = 1

# Nuevo Inline para las imágenes del producto
# Permite gestionar varias imágenes de un producto directamente en su página de administración.
class ProductImageInline(admin.StackedInline):
    model = ProductImage
    extra = 1 # Muestra 1 formulario vacío para subir una nueva imagen
    # Opcional: Para mostrar una vista previa de la imagen
    fields = ['image', 'image_preview']
    readonly_fields = ['image_preview']

    def image_preview(self, obj):
        if obj.image:
            return mark_safe(f'<img src="{obj.image.url}" style="max-height: 200px; max-width: 200px;" />')
        return "Sin imagen"
    image_preview.short_description = "Previsualización"


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'price', 'get_discounted_price', 'on_sale', 'sku', 'stock']
    list_filter = ['category', 'available', 'offer__is_active']
    search_fields = ['name', 'sku']
    list_editable = ['price', 'stock']
    inlines = [ProductImageInline, OfferInline] # Aquí se añade el ProductImageInline

    def get_discounted_price(self, obj):
        if obj.on_sale():
            discount_price = obj.get_discounted_price()
            return f"${discount_price:.2f}"
        return "N/A"
    get_discounted_price.short_description = "Precio con Oferta"

    def on_sale(self, obj):
        return obj.on_sale()
    on_sale.short_description = "En Oferta"
    on_sale.boolean = True

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'customer_email', 'total_paid', 'created_at']
    list_filter = ['created_at']
    search_fields = ['user__email', 'customer_email', 'id']
    inlines = []
    readonly_fields = ['total_paid', 'created_at']

@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['order', 'product', 'quantity', 'price']
    search_fields = ['product__name']
    list_filter = ['order']

@admin.register(ShippingAddress)
class ShippingAddressAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'street_address', 'city', 'country', 'user', 'is_default']
    list_filter = ['country', 'is_default']
    search_fields = ['user__email', 'full_name', 'city']
    list_editable = ['is_default']

@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ['code', 'discount', 'valid_from', 'valid_to', 'active']
    list_filter = ['active', 'valid_from', 'valid_to']
    search_fields = ['code']
    list_editable = ['active']