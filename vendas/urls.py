from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('compra/<uuid:codigo>/', views.acompanhar_compra, name='acompanhar_compra'),
    path('api/compra/<uuid:codigo>/', views.api_status_compra, name='api_status_compra'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('api/dashboard/', views.api_dashboard_dados, name='api_dashboard_dados'),
    path('dashboard/simular/', views.simular_demanda, name='simular_demanda'),
]