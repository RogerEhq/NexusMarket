from django.urls import path
from django.contrib.auth import views as auth_views
from django.views.generic.edit import CreateView
from .forms import CustomUserCreationForm
from . import views

urlpatterns = [
    # Redirige a la página de inicio ('/') después de un inicio de sesión exitoso
    path('login/', auth_views.LoginView.as_view(template_name='accounts/login.html', next_page='/'), name='login'),

    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('register/', CreateView.as_view(
        template_name='accounts/register.html',
        form_class=CustomUserCreationForm,
        success_url='/accounts/login/'
    ), name='register'),
]