from django.test import TestCase
from datetime import date, timedelta

from django.contrib.auth.models import Group, Permission, User
from django.urls import reverse
from django.utils import timezone

from apps.admissions.models import Student
from apps.finance.models import Invoice, InvoiceLine


class ReportAccessTests(TestCase):
    def setUp(self):
        self.finance_user = User.objects.create_user(
            username='report-finance',
            password='strong-password-92',
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name='Finance Officer')
        self.finance_user.groups.add(group)
        student_user = User.objects.create_user(
            username='report-student',
            first_name='=2+2',
            last_name='Student',
        )
        self.student = Student.objects.create(
            user=student_user,
            student_id='CCREPORT01',
            phone='0771234567',
        )
        self.invoice = Invoice.objects.create(
            student=self.student,
            due_date=date.today() + timedelta(days=5),
            created_by=self.finance_user,
        )
        InvoiceLine.objects.create(
            invoice=self.invoice,
            description='Tuition',
            unit_price='100.00',
        )
        self.invoice.status = 'unpaid'
        self.invoice.issued_at = timezone.now()
        self.invoice.save()

    def test_finance_csv_requires_finance_access_and_sanitizes_formulas(self):
        self.client.force_login(self.finance_user)
        response = self.client.get(reverse('reports:finance-csv'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn(b"'=2+2 Student", response.content)
        self.assertEqual(
            self.client.get(reverse('reports:dashboard')).status_code,
            403,
        )

    def test_general_reports_require_an_explicit_permission(self):
        report_user = User.objects.create_user(
            username='report-reader',
            password='strong-password-92',
            is_staff=True,
        )
        report_user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label='reports',
                codename='view_reports',
            )
        )
        self.client.force_login(report_user)

        self.assertEqual(
            self.client.get(reverse('reports:dashboard')).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse('reports:finance-csv')).status_code,
            403,
        )
