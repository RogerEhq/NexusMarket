# dashboard/views.py
from django.contrib import admin
from django.shortcuts import render
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum
from django.utils import timezone
from datetime import timedelta
# IMPORTANTE: Importar los modelos de la app 'orders'
from orders.models import Order, OrderItem
# ELIMINADO: from django.contrib import admin (Ya no se necesita)


@staff_member_required
def admin_dashboard(request):
    now = timezone.now()
    last_month = now - timedelta(days=30)
    last_week = now - timedelta(days=7)

    # --- 1. Ingresos totales del último mes ---
    monthly_revenue = Order.objects.filter(
        created_at__gte=last_month,
        status='paid'
    ).aggregate(
        total=Sum('total_paid')
    )['total'] or 0.00

    # --- 2. Número de pedidos en la última semana ---
    weekly_orders_count = Order.objects.filter(
        created_at__gte=last_week
    ).count()

    # --- 3. Top 5 productos más vendidos ---
    top_selling_products = OrderItem.objects.values(
        'product__name'
    ).annotate(
        total_sold=Sum('quantity')
    ).order_by('-total_sold')[:5]

    # --- 4. Últimos 5 pedidos recibidos ---
    latest_orders = Order.objects.all().order_by('-created_at')[:5]

    context = {
        'monthly_revenue': monthly_revenue,
        'weekly_orders_count': weekly_orders_count,
        'top_selling_products': top_selling_products,
        'latest_orders': latest_orders,
        'site_header': 'NexusMarket - Dashboard de Administración',
    }

    return render(request, 'admin/dashboard.html', context)
#admin.site.index = admin_dashboard