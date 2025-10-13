# dashboard/urls.py
from django.contrib import admin
from django.urls import path
from . import views

urlpatterns = [
    # Esto coincide con la ruta vacía, que se convierte en /admin/
    path('', views.admin_dashboard, name='admin_dashboard'),
    path('admin/', admin.site.urls),
]