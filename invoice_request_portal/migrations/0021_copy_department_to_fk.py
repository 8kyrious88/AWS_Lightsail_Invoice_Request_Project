from django.db import migrations


def copy_department_to_fk(apps, schema_editor):
    Employees = apps.get_model('invoice_request_portal', 'Employees')
    Department = apps.get_model('invoice_request_portal', 'Department')

    for name in Employees.objects.exclude(department='').values_list('department', flat=True).distinct():
        Department.objects.get_or_create(name=name)

    for employee in Employees.objects.exclude(department=''):
        employee.department_new = Department.objects.get(name=employee.department)
        employee.save(update_fields=['department_new'])


class Migration(migrations.Migration):

    dependencies = [
        ('invoice_request_portal', '0020_department_employees_department_new'),
    ]

    operations = [
        migrations.RunPython(copy_department_to_fk, migrations.RunPython.noop),
    ]
