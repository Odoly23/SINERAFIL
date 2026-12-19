from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name="dashboard"),
    path('', views.reports, name="reports"),
    path('margin/', views.margin_category, name="margin-category"),
    path('labels/', views.part_labels, name="part-labels"),
    path('invoice/<int:pk>/', views.repair_invoice, name="repair-invoice"),
]
