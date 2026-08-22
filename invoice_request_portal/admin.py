import re
from datetime import datetime
from decimal import Decimal

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.models import User
from django.contrib.auth.admin import UserAdmin
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import path, reverse

import openpyxl

from .models import InventoryDetails, Employees, Customers, InvoiceRequestLogger, Department
from .forms import CustomUserCreationForm

# Register your models here.

def _excel_cell_value(value):
    if value is None:
        return ''
    if isinstance(value, (int, float, str, bool, datetime)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    return str(value)

@admin.action(description='Export selected as Excel')
def export_as_excel(modeladmin, request, queryset):
    meta = modeladmin.model._meta
    field_names = [field.name for field in meta.fields]
    m2m_field_names = [field.name for field in meta.many_to_many]
    headers = field_names + m2m_field_names

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = meta.verbose_name_plural.title()[:31]
    ws.append(headers)

    for obj in queryset:
        row = [_excel_cell_value(getattr(obj, name)) for name in field_names]
        row += [
            ', '.join(str(related) for related in getattr(obj, name).all())
            for name in m2m_field_names
        ]
        ws.append(row)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename={meta.model_name}.xlsx'
    wb.save(response)
    return response


class ExcelImportForm(forms.Form):
    excel_file = forms.FileField(label='Excel file (.xlsx)')


# Maps a relation field's name to the field on the related model used to look
# up existing rows, since the export writes related objects out as plain text
# (their __str__), not their id.
RELATED_LOOKUP_FIELDS = {
    'user': 'username',
    'department': 'name',
}

# Matches the "(Department)" suffix export_as_excel writes for any Employees
# reference, e.g. "John Tan (Corporate)".
EMPLOYEE_WITH_DEPARTMENT_RE = re.compile(r'^(?P<name>.*)\s\((?P<department>[^()]*)\)$')

def _resolve_related(field, raw_value):
    related_model = field.remote_field.model
    lookup_value = str(raw_value).strip()

    if related_model is Employees:
        # Employees.name isn't unique, so prefer the "Name (Department)" format
        # written on export; a bare name still works as long as it's unique.
        match = EMPLOYEE_WITH_DEPARTMENT_RE.match(lookup_value)
        if match:
            return Employees.objects.get(
                name=match.group('name').strip(),
                department__name=match.group('department').strip(),
            )
        return Employees.objects.get(name=lookup_value)

    lookup_field = RELATED_LOOKUP_FIELDS.get(field.name)
    if lookup_field is None:
        raise ValueError(f"Don't know how to import the '{field.name}' column.")
    return related_model.objects.get(**{lookup_field: lookup_value})

def _coerce_scalar(field, raw_value):
    is_blank = raw_value is None or raw_value == ''
    internal_type = field.get_internal_type()
    if internal_type in ('CharField', 'TextField', 'EmailField'):
        # These are rarely null=True (Django convention is '' for "no value" on
        # text fields), so a blank cell should become '' there, not NULL — using
        # None unconditionally causes a NOT NULL violation on required text fields.
        if is_blank:
            return None if field.null else ''
        return str(raw_value)
    if is_blank:
        return None
    if internal_type == 'IntegerField':
        return int(raw_value)
    if internal_type == 'DecimalField':
        return Decimal(str(raw_value))
    if internal_type == 'DateTimeField':
        return raw_value if isinstance(raw_value, datetime) else str(raw_value)
    return raw_value


class ExcelImportExportMixin:
    change_list_template = 'admin/excel_import/change_list.html'
    actions = [export_as_excel]

    def get_urls(self):
        opts = self.model._meta
        custom_urls = [
            path(
                'import-excel/',
                self.admin_site.admin_view(self.import_excel_view),
                name=f'{opts.app_label}_{opts.model_name}_import_excel',
            ),
        ]
        return custom_urls + super().get_urls()

    def import_excel_view(self, request):
        opts = self.model._meta
        changelist_url = reverse(f'admin:{opts.app_label}_{opts.model_name}_changelist')

        if request.method == 'POST':
            form = ExcelImportForm(request.POST, request.FILES)
            if form.is_valid():
                created, skipped, row_errors = self._import_excel(request.FILES['excel_file'])
                if created:
                    messages.success(request, f"Imported {created} {opts.verbose_name_plural}.")
                if skipped:
                    messages.info(request, f"Skipped {skipped} row(s) that exactly matched an existing record.")
                for row_num, error in row_errors:
                    messages.error(request, f"Row {row_num}: {error}")
                if not row_errors:
                    return redirect(changelist_url)
        else:
            form = ExcelImportForm()

        context = dict(
            self.admin_site.each_context(request),
            title=f"Import {opts.verbose_name_plural}",
            form=form,
            opts=opts,
            changelist_url=changelist_url,
        )
        return render(request, 'admin/excel_import/import_form.html', context)

    def _import_excel(self, excel_file):
        wb = openpyxl.load_workbook(excel_file, data_only=True)
        ws = wb.active
        rows = ws.iter_rows(values_only=True)

        try:
            header_row = next(rows)
        except StopIteration:
            return 0, 0, [(1, 'The file is empty.')]
        headers = [str(cell).strip() if cell is not None else '' for cell in header_row]

        meta = self.model._meta
        field_lookup = {
            field.name: field
            for field in list(meta.fields) + list(meta.many_to_many)
            if field.name != 'id'
        }
        m2m_names = {field.name for field in meta.many_to_many}

        created = 0
        skipped = 0
        row_errors = []
        for row_num, row in enumerate(rows, start=2):
            if all(cell in (None, '') for cell in row):
                continue
            values = dict(zip(headers, row))
            try:
                with transaction.atomic():
                    concrete_kwargs = {}
                    m2m_values = {}
                    for name, raw_value in values.items():
                        field = field_lookup.get(name)
                        if field is None:
                            continue
                        if name in m2m_names:
                            related_names = (
                                [v.strip() for v in str(raw_value).split(',') if v.strip()] if raw_value else []
                            )
                            m2m_values[name] = [_resolve_related(field, v) for v in related_names]
                            continue
                        if field.is_relation:
                            concrete_kwargs[name] = (
                                _resolve_related(field, raw_value) if raw_value not in (None, '') else None
                            )
                        else:
                            concrete_kwargs[name] = _coerce_scalar(field, raw_value)

                    if self._find_exact_duplicate(concrete_kwargs, m2m_values):
                        skipped += 1
                        continue

                    obj = self.model.objects.create(**concrete_kwargs)
                    for name, related_objs in m2m_values.items():
                        getattr(obj, name).set(related_objs)
                created += 1
            except Exception as exc:
                row_errors.append((row_num, str(exc)))
        return created, skipped, row_errors

    def _find_exact_duplicate(self, concrete_kwargs, m2m_values):
        """A row is only rejected if every field matches an existing record exactly
        — including which related objects are set on its many-to-many fields, not
        just the plain columns."""
        candidates = self.model.objects.filter(**concrete_kwargs)
        if not m2m_values:
            return candidates.exists()
        for candidate in candidates:
            if all(
                set(getattr(candidate, name).values_list('pk', flat=True)) == {obj.pk for obj in related_objs}
                for name, related_objs in m2m_values.items()
            ):
                return True
        return False


admin.site.unregister(User)
@admin.register(User)
class NewAdmin(UserAdmin):
    add_form = CustomUserCreationForm
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': ('username', 'password1', 'password2', 'email'),
            }
        ),
        (
            'Employee Info',
            {
                'fields':('department', 'full_name')
            }
        )
    )
    readonly_fields = ('date_joined', 'last_login')

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            employee, created = Employees.objects.get_or_create(
                user = obj,
                defaults = {
                    'email':form.cleaned_data['email'],
                    'department': form.cleaned_data['department'],
                    'name' : form.cleaned_data['full_name'],
                }
            )
            if not created:
                employee.email = form.cleaned_data['email']
                employee.department = form.cleaned_data['department']
                employee.name = form.cleaned_data['full_name']
                employee.save()

@admin.register(InventoryDetails)
class InventoryDetailsAdmin(ExcelImportExportMixin, admin.ModelAdmin):
    list_display = ('sku', 'display_product_name', 'code', 'product_name', 'qom', 'uom', 'price_list', 'get_persons_in_charge', 'is_hidden')
    list_editable = ('is_hidden',)
    list_filter = ('is_hidden',)
    search_fields = ('sku',)

    @admin.display(description='Person In Charge')
    def get_persons_in_charge(self, obj):
        return ', '.join(obj.person_in_charge.values_list('name', flat=True))

@admin.register(Department)
class DepartmentAdmin(ExcelImportExportMixin, admin.ModelAdmin):
    list_display = ('name', 'head_of_department_name', 'head_of_department_email', 'buddy_system_enabled')
    list_editable = ('buddy_system_enabled',)
    search_fields = ('name',)

@admin.register(Employees)
class EmployeesAdmin(ExcelImportExportMixin, admin.ModelAdmin):
    list_display = ('name', 'email', 'department')
    list_filter = ('department',)

@admin.register(Customers)
class CustomersAdmin(ExcelImportExportMixin, admin.ModelAdmin):
    list_display = ('customer_code', 'company_name', 'point_of_contact', 'contact_number', 'email_address', 'billing_address', 'delivery_address', 'get_persons_in_charge')
    search_fields = ('company_name',)

    @admin.display(description='Person In Charge')
    def get_persons_in_charge(self, obj):
        return ', '.join(obj.person_in_charge.values_list('name', flat=True))

@admin.register(InvoiceRequestLogger)
class InvoiceRequestLoggerAdmin(ExcelImportExportMixin, admin.ModelAdmin):
    list_display = ('counter', 'requester', 'timestamp')
