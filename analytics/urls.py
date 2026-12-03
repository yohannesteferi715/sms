from django.urls import path

from . import views

app_name = 'analytics'

urlpatterns = [
    path('', views.admin_dashboard, name='dashboard'),
    path('attendance/', views.annual_attendance_dashboard, name='attendance_dashboard'),
]
