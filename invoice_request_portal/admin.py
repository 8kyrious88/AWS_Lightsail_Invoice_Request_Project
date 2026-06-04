from django.contrib import admin
from django.contrib.auth.models import User
from django.contrib.auth.admin import UserAdmin
from .models import InventoryDetails, Employees, Customers, InvoiceRequestLogger
# Register your models here.

admin.site.unregister(User)
@admin.register(User)
class NewAdmin(UserAdmin):
    readonly_fields = ('date_joined', 'last_login')

@admin.register(InventoryDetails)
class InventoryDetailsAdmin(admin.ModelAdmin):
    list_display = ('sku', 'display_product_name', 'code', 'product_name', 'qom', 'uom', 'price_list', 'department_in_charge')
    search_fields = ('sku',)

@admin.register(Employees)
class EmployeesAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'department')

@admin.register(Customers)
class CustomersAdmin(admin.ModelAdmin):
    list_display = ('company_name', 'point_of_contact', 'contact_number', 'email_address', 'billing_address', 'delivery_address', 'department_in_charge')

@admin.register(InvoiceRequestLogger)
class InvoiceRequestLoggerAdmin(admin.ModelAdmin):
    list_display = ('counter', 'requester', 'timestamp')
