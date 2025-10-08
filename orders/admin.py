# orders/admin.py (CORREGIDO)

from django.contrib import admin
from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    raw_id_fields = ['product']
    readonly_fields = ['product', 'price', 'quantity']
    can_delete = False
    max_num = 0
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    # Asegúrate que list_display use los campos que SÍ existen.
    list_display = [
        'id',
        'user',  # Usamos 'user' en lugar de 'customer'
        'customer_email',
        'total_paid',
        'status',
        'is_paid',
        'created_at'
    ]

    list_filter = ['status', 'is_paid', 'created_at']
    search_fields = ['customer_email', 'user__username', 'stripe_session_id']

    inlines = [OrderItemInline]

    # --- CORRECCIÓN CLAVE AQUÍ ---
    readonly_fields = [
        'user',
        'customer_email',
        'stripe_session_id',
        'is_paid',
        'coupon_code',
        'total_paid',
        'created_at',

        # Corregido de 'shipping_address_line' a 'shipping_address'
        'shipping_address',
        'city',
        'country',
        'zip_code',
        'shipping_address_obj',  # Campo FK (si ya fue migrado)
        'first_name',
        'last_name',
    ]