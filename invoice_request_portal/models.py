from django.db import models

# Create your models here.
class Employees(models.Model):
    name = models.CharField(max_length=100, unique=True)
    email = models.EmailField()
    department = models.CharField(max_length=100)
    
    def __str__(self):
        return self.name

class InventoryDetails(models.Model):
    sku = models.CharField(max_length=100)
    display_product_name = models.CharField(max_length=500)
    code = models.CharField(max_length=100)
    product_name = models.CharField(max_length=500)
    qom = models.IntegerField()
    uom = models.CharField(max_length=50)
    price_list = models.CharField(max_length=50)
    department_in_charge = models.ForeignKey(Employees, on_delete=models.RESTRICT, default=None, null=True)

    class Meta:
        db_table = 'invoice_request_portal_inventory_details'

class Customers(models.Model):
    company_name = models.CharField(max_length=255)
    point_of_contact = models.CharField(max_length=255)
    contact_number = models.CharField(max_length=255)
    email_address = models.EmailField()
    billing_address = models.TextField()
    delivery_address = models.TextField()
    department_in_charge = models.ForeignKey(Employees, on_delete=models.RESTRICT, default=None, null=True)

class InvoiceRequestLogger(models.Model):
    counter = models.CharField(max_length=100)
    requester = models.ForeignKey(Employees, on_delete=models.RESTRICT, default=None, null=True)
    timestamp = models.DateTimeField()
