# dashboard/admin.py
from django.contrib import admin
from django.urls import path
from .views import admin_dashboard # Importa tu vista

# Define una clase AdminSite personalizada
class CustomAdminSite(admin.AdminSite):
    site_header = "NexusMarket - Administración"
    site_title = "NexusMarket Admin"
    index_title = "Dashboard de Rendimiento"

    # Sobrescribe el método index para que use tu vista personalizada
    def index(self, request, extra_context=None):
        return admin_dashboard(request)

# Crea una instancia de tu sitio de administración personalizado
custom_admin_site = CustomAdminSite(name='custom_admin')

# Registra las apps de tu proyecto en este nuevo sitio
# Necesitarás importar y registrar tus modelos aquí
# Ejemplo:
# from orders.models import Order
# custom_admin_site.register(Order) 
# ... Registra todos tus modelos aquí.

# IMPORTANTE: Si quieres mantener el estilo tradicional del admin,
# puedes usar este enfoque en su lugar:
# admin.site.index = admin_dashboard 
# Y seguir los pasos de la sección B.