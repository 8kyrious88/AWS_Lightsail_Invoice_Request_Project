from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db.models import Min
from django.utils import timezone
from .forms import InvoiceRequestForm, InvoiceItemForm
from .billing import export_billing_file
from .models import InventoryDetails, Employees, Customers, InvoiceRequestLogger

import os
import pandas as pd

def logout_view(request):
    logout(request)
    return redirect('login')

@login_required
def home(request):
    employee = Employees.objects.get(user=request.user)
    header_form = InvoiceRequestForm()
    items_invalid = False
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
        items_invalid = not all(f.is_valid() for f in item_forms)
        if header_form.is_valid() and not items_invalid:
            employees = Employees.objects.all()
            customers = Customers.objects.all()
            
            last_invoice_log = InvoiceRequestLogger.objects.last()
            if last_invoice_log is None:
                serial_number = "OWR-00001"
            else:
                last_number = int(last_invoice_log.counter.split('-')[1])
                serial_number = f"OWR-{last_number + 1:05d}"

            customer = header_form.cleaned_data['customer']
            poc = header_form.cleaned_data['point_of_contact']
            remark = header_form.cleaned_data['remarks']
            cc_emails = header_form.cleaned_data['cc_emails']

            customer_obj = customers.get(company_name=customer, point_of_contact=poc)
            customer_name = customer_obj.company_name
            customer_code = customer_obj.customer_code
            billing_address = customer_obj.billing_address
            # The requestor can edit the auto-filled delivery address before
            # submitting, so use whatever they actually submitted.
            delivery_address = header_form.cleaned_data['delivery_address'] or customer_obj.delivery_address
            phone_number = customer_obj.contact_number

            requester = employee.name
            department = employee.department.name

            df = pd.DataFrame([f.cleaned_data for f in item_forms])

            below_threshold_items = []
            for item_form in item_forms:
                data = item_form.cleaned_data
                default_price = InventoryDetails.objects.filter(
                    display_product_name=data['product_name']
                ).aggregate(Min('default_price'))['default_price__min']
                if default_price is not None and data['unit_price'] < default_price:
                    below_threshold_items.append({
                        'product_name': data['product_name'],
                        'unit_price': data['unit_price'],
                        'default_price': default_price,
                    })

            if below_threshold_items:
                hod_email = employee.department.head_of_department_email
                if hod_email and hod_email not in cc_emails:
                    cc_emails = cc_emails + [hod_email]

            export_billing_file(requester=requester,
                                department=department,
                                orders_details_dataframe=df,
                                customer_name=customer_name,
                                billing_address=billing_address,
                                delivery_address=delivery_address,
                                point_of_contact=poc,
                                contact_no=phone_number,
                                pic_email_address="chunping.ng@gjh.com.sg, "+", ".join(cc_emails),
                                requester_email=employee.email,
                                serial_number=serial_number,
                                customer_code=customer_code,
                                remark=remark,
                                below_threshold_items=below_threshold_items)
            
            new_log = InvoiceRequestLogger(counter=serial_number,requester=employee,timestamp=timezone.now())
            new_log.save()
            messages.success(request, "Invoice request submitted successfully.")
            return redirect('invoice_request')
    products_data = list(
        InventoryDetails.objects.filter(person_in_charge=employee, is_hidden=False)
        .values('display_product_name', 'default_price')
        .distinct()
    )
    customers_data = list(Customers.objects.values('company_name', 'person_in_charge__id').distinct())
    contact_point_data = list(Customers.objects.values('point_of_contact', 'company_name', 'delivery_address'))
    department_emails = []
    if employee.department.buddy_system_enabled:
        department_emails = list(
            Employees.objects.filter(department=employee.department)
            .exclude(pk=employee.pk)
            .values_list('email', flat=True)
        )
    header_initial = {
        'customer': header_form['customer'].value() or '',
        'point_of_contact': header_form['point_of_contact'].value() or '',
    }
    default_cc_email = os.environ.get('cc_email', '')
    # The requester always receives a copy themselves, regardless of department.
    receiver_email = ", ".join(
        part for part in [os.environ.get('receiver_email', ''), employee.email] if part
    )
    return render(request, template_name="invoice_request_form.html", context={
        'employee': employee,
        'products_data': products_data,
        'customers_data': customers_data,
        'contact_point_data': contact_point_data,
        'department_emails': department_emails,
        'default_cc_email': default_cc_email,
        'receiver_email': receiver_email,
        'header_form': header_form,
        'header_initial': header_initial,
        'items_invalid': items_invalid,
    })

