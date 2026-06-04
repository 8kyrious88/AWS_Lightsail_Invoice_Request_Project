from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from .forms import InvoiceRequestForm, InvoiceItemForm
from .billing import export_billing_file
from .models import InventoryDetails, Employees, Customers, InvoiceRequestLogger

import pandas as pd
from datetime import datetime

@login_required
def home(request):
    if request.method == "POST":
        header_form = InvoiceRequestForm(request.POST)
        product_names = request.POST.getlist('product_name[]')
        qty = request.POST.getlist('qty[]')
        unit_price = request.POST.getlist('unit_price[]')
        amount = request.POST.getlist('amount[]')
        item_forms = [
            InvoiceItemForm({
                'product_name': p,
                'qty': q,
                'unit_price': u,
                'amount': a,
            })
            for p, q, u, a in zip(product_names, qty, unit_price, amount)
        ]
        if header_form.is_valid() and all(f.is_valid() for f in item_forms):
            employees = Employees.objects.all()
            customers = Customers.objects.all()
            
            last_invoice_log = InvoiceRequestLogger.objects.last()
            if last_invoice_log is None:
                serial_number = "IR-00001"
            else:
                last_number = int(last_invoice_log.counter.split('-')[1])
                serial_number = f"IR-{last_number + 1:05d}"

            requester = header_form.cleaned_data['requestor_name']
            customer = header_form.cleaned_data['customer']
            poc = header_form.cleaned_data['point_of_contact']
            remark = header_form.cleaned_data['remarks']
            customer_obj = customers.get(company_name=customer, point_of_contact=poc)
            customer_name = customer_obj.company_name
            billing_address = customer_obj.billing_address
            delivery_address = customer_obj.delivery_address
            phone_number = customer_obj.contact_number
            employee = employees.get(name=requester)
            department = employee.department
            email_address = employee.email
            df = pd.DataFrame([f.cleaned_data for f in item_forms])

            export_billing_file(requester=requester,
                                department=department,
                                orders_details_dataframe=df,
                                customer_name=customer_name,
                                billing_address=billing_address,
                                delivery_address=delivery_address,
                                point_of_contact=poc,
                                contact_no=phone_number,
                                pic_email_address=email_address,
                                serial_number=serial_number,
                                remark=remark)
            
            new_log = InvoiceRequestLogger(counter=serial_number,requester=employee,timestamp=datetime.now())
            new_log.save()

    products_data = list(InventoryDetails.objects.select_related('department_in_charge').values('display_product_name', 'department_in_charge__name'))
    employee_names = list(Employees.objects.values_list('name', flat=True))
    customers_data = list(Customers.objects.select_related('department_in_charge').values('company_name', 'department_in_charge__name'))
    contact_point_data = list(Customers.objects.values('point_of_contact','company_name'))
    return render(request, template_name="invoice_request_form.html", context={
        'products_data': products_data,
        'employee_names': employee_names,
        'customers_data': customers_data,
        'contact_point_data':contact_point_data
    })

