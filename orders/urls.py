from django.urls import path
from . import views

app_name = 'orders'

urlpatterns = [
    # URLs para el carrito
    path('add_to_cart/', views.add_to_cart, name='add_to_cart'),
    path('cart/', views.cart_view, name='cart'),

    # URLs para el proceso de checkout y pago
    path('checkout/', views.checkout, name='checkout'),
    path('checkout/process/', views.process_payment, name='process_payment'),

    # URLs de redirección de Stripe
    path('checkout/success/', views.order_success, name='order_success'),
    path('checkout/cancel/', views.order_cancel, name='order_cancel'),

    # URLs para el panel del usuario
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('dashboard/orders/', views.order_history_view, name='order_history'),
    path('dashboard/orders/<int:order_id>/', views.order_detail_view, name='order_detail'),
    path('checkout/', views.checkout_view, name='checkout'),
    path('apply-coupon/', views.apply_coupon, name='apply_coupon'),
    path('checkout/success/', views.payment_successful, name='payment_successful'),
]
