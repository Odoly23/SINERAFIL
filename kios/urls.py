from django.urls import path
from . import views

urlpatterns = [
    path('', views.kios, name="kios"),
    path('scan/', views.kios_scan, name="kios-scan"),
    path('search/', views.kios_search, name="kios-search"),
    path('checkout/', views.kios_checkout, name="kios-checkout"),
    path('history/', views.sale_list, name="sale-list"),
    path('detail/<int:pk>/', views.sale_detail, name="sale-detail"),
    path('receipt/<int:pk>/', views.sale_receipt, name="sale-receipt"),
    path('pdf/<int:pk>/', views.sale_pdf, name="sale-pdf"),
    path('void/<int:pk>/', views.sale_void, name="sale-void"),
]
