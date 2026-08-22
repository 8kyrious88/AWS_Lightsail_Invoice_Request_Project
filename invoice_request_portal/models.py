from django.db import models
from django.contrib.auth.models import User

# Create your models here.
class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    head_of_department_name = models.CharField(max_length=100, null=True, blank=True)
    head_of_department_email = models.EmailField(null=True, blank=True)
    buddy_system_enabled = models.BooleanField(default=True)

    def __str__(self):
        return self.name

class Employees(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    user = models.OneToOneField(User, on_delete=models.PROTECT)
    
    def __str__(self):
        # name isn't unique, so include the department to disambiguate — shows
        # up anywhere Django renders this model as a choice label, e.g. the
        # person_in_charge widget and the requester dropdown/list column.
        return f"{self.name} ({self.department.name})"

class Customers(models.Model):
    customer_code = models.CharField(max_length=20, null=True, blank=True)
    company_name = models.CharField(max_length=255)
    point_of_contact = models.CharField(max_length=255)
    contact_number = models.CharField(max_length=255, null=True, blank=True)
    email_address = models.EmailField(null=True, blank=True)
    billing_address = models.TextField(null=True, blank=True)
    delivery_address = models.TextField(null=True, blank=True)
    person_in_charge = models.ManyToManyField(Employees, blank=True, related_name='customers')

    def __str__(self):
        return self.company_name

class InventoryDetails(models.Model):
    sku = models.CharField(max_length=100)
    display_product_name = models.CharField(max_length=500)
    code = models.CharField(max_length=100)
    product_name = models.CharField(max_length=500)
    qom = models.IntegerField()
    uom = models.CharField(max_length=50)
    price_list = models.CharField(max_length=50)
    default_price = models.DecimalField(max_digits=10, decimal_places=2)
    person_in_charge = models.ManyToManyField(Employees, blank=True, related_name='inventory_items')
    is_hidden = models.BooleanField(default=False, verbose_name='hide')

    class Meta:
        db_table = 'invoice_request_portal_inventory_details'
    
    def __str__(self):
        return self.sku

class InvoiceRequestLogger(models.Model):
    counter = models.CharField(max_length=100)
    requester = models.ForeignKey(Employees, on_delete=models.RESTRICT, default=None, null=True)
    timestamp = models.DateTimeField()

    def __str__(self):
        return self.counter
