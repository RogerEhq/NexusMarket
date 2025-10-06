# project_name/urls.py
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include

from dashboard.views import admin_dashboard
from ecommerce_project import settings

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('store.urls')),
    path('accounts/', include('accounts.urls')),
    path('pedidos/', include('orders.urls')),  # ← esto es lo que activa /pedidos/checkout/success
    path('admin/dashboard/', admin_dashboard, name='admin_dashboard'),

]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)