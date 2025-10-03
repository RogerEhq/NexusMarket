from django.contrib import admin
from .models import Order, OrderItem

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    raw_id_fields = ['product']
    readonly_fields = ['price']
    extra = 0

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'customer', 'customer_email', 'total_paid', 'status', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['customer_email', 'customer__username']
    inlines = [OrderItemInline]
    readonly_fields = ['customer', 'customer_email', 'shipping_address', 'city', 'country', 'zip_code', 'total_paid', 'created_at']