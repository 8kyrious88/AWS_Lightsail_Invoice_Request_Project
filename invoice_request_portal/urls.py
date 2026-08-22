from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name="invoice_request"),
    path('logout/', views.logout_view, name="logout"),
]
