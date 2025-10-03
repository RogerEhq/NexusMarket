from django.urls import path

from . import views
from .views import product_list_view, product_detail_view, add_to_cart, cart_count_fragment

# Define el "namespace" para tu aplicación. ¡Esto es lo que resuelve tu error!
app_name = 'store'

urlpatterns = [
    # URL principal que muestra todos los productos
    path('', views.product_list_view, name='product_list'),

    # URL para ver los productos de una categoría específica
    # <slug:category_slug> captura el slug de la URL y lo pasa a la vista
    path('category/<slug:category_slug>/', views.product_list_view, name='product_list_by_category'),

    # URL para la página de detalles de un producto
    path('producto/<int:pk>/', views.product_detail_view, name='product_detail'),

    # URL para añadir productos al carrito
    path('add-to-cart/', views.add_to_cart, name='add_to_cart'),

    # URL para obtener el conteo de ítems del carrito (generalmente para solicitudes AJAX)
    path('cart-count/', views.cart_count_fragment, name='cart_count_fragment'),
    path('search/', views.search_results, name='search_results'),
]