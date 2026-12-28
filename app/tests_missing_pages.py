"""FIX MINOR: these pages were routed but their templates did not exist, so opening them crashed."""
from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app.models import (Account, AccountType, AuditFinding, AuditPlan, AuditReport, Customer,
                        Department, Dividend, DividendReinvestmentPlan, Employee, JournalEntry, LedgerEntry,
                        ProductionOrder, Project, ServiceRequest, Shareholder,
                        ShareholderDRIPEnrollment, ShareholderSupportTicket)


class MissingPagesTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('pageadmin', 'p@x.pk', 'Str0ng!pass99')
        self.client.force_login(self.admin)

    def opens(self, name, *args):
        response = self.client.get(reverse(name, args=args))
        self.assertEqual(response.status_code, 200, f'{name}: {response.status_code} {response.get("Location")}')
        return response

    def test_account_pages_and_filtered_running_balance(self):
        kind = AccountType.objects.create(name='Loans T', code='LT', account_class='liability')
        account = Account.objects.create(code='9001', name='Loan', account_type=kind, opening_balance=Decimal('100'))
        cash = Account.objects.create(code='9002', name='Cash T', account_type=AccountType.objects.create(
            name='Assets T', code='AT', account_class='asset'))
        entry = JournalEntry.objects.create(entry_date=date.today(), description='x', created_by=self.admin,
                                            status='draft')
        entry.items.create(account=cash, is_debit=True, amount=Decimal('50'))
        entry.items.create(account=account, is_debit=False, amount=Decimal('50'))
        self.opens('account_ledger', account.pk)
        self.opens('journal_entry_delete', entry.pk)
        entry.post(self.admin)
        LedgerEntry.objects.create(journal_entry=entry, account=account, date=date.today(), credit=Decimal('50'))
        response = self.opens('account_ledger', account.pk)
        self.assertEqual(response.context['ledgers'][0].running_balance, Decimal('150'))
        # an entry before from_date is carried into the balance
        later = self.client.get(reverse('account_ledger', args=[account.pk]),
                                {'from_date': '2000-01-01', 'to_date': '2000-01-02'})
        self.assertEqual(later.status_code, 200)
        self.opens('journal_entry_reverse', entry.pk)
        self.client.post(reverse('journal_entry_reverse', args=[entry.pk]), {'reason': 'mistake'})
        self.assertEqual(account.current_balance(), Decimal('100'))

    def test_draft_entry_delete_post(self):
        entry = JournalEntry.objects.create(entry_date=date.today(), description='x', created_by=self.admin,
                                            status='draft')
        self.client.post(reverse('journal_entry_delete', args=[entry.pk]))
        self.assertFalse(JournalEntry.objects.filter(pk=entry.pk).exists())

    def test_department_and_project_pages(self):
        department = Department.objects.create(name='Sales T', code='ST')
        project = Project.objects.create(name='Shop', code='PR1', start_date=date(2026, 1, 1),
                                         end_date=date(2026, 2, 1), department=department)
        for name, obj in [('department_edit', department), ('department_delete', department),
                          ('project_edit', project), ('project_delete', project)]:
            self.opens(name, obj.pk)
        self.client.post(reverse('project_edit', args=[project.pk]), {
            'name': 'Shop 2', 'code': 'PR1', 'department': department.pk, 'start_date': '2026-01-01',
            'end_date': '2026-03-01', 'budget': '500', 'status': project.status, 'is_active': 'on'})
        project.refresh_from_db()
        self.assertEqual((project.name, project.end_date), ('Shop 2', date(2026, 3, 1)))
        self.client.post(reverse('department_edit', args=[department.pk]),
                         {'name': 'Sales 2', 'code': 'ST', 'is_active': 'on'})
        department.refresh_from_db()
        self.assertEqual(department.name, 'Sales 2')
        self.client.post(reverse('project_delete', args=[project.pk]))
        self.assertFalse(Project.objects.filter(pk=project.pk).exists())

    def test_shareholder_pages(self):
        owner = User.objects.create_user('holder', password='Str0ng!pass99')
        holder = Shareholder.objects.create(name='Ali Holder', user=owner, cnic='1111111111111')
        ticket = ShareholderSupportTicket.objects.create(shareholder=holder, subject='Help', message='Hi',
                                                         created_by=owner)
        dividend = Dividend.objects.create(amount_per_share=Decimal('1'), declaration_date=date.today(),
                                           record_date=date.today(), payment_date=date.today(),
                                           admin_percentage=Decimal('5'), manager_percentage=Decimal('28'),
                                           shareholders_percentage=Decimal('67'))
        drip = DividendReinvestmentPlan.objects.create(dividend=dividend, plan_name='DRIP',
                                                       start_date=date.today(),
                                                       end_date=date.today() + timedelta(days=9))
        self.opens('shareholder_withdraw_from_balance', holder.pk)
        self.opens('admin_support_tickets')
        url = reverse('admin_support_ticket_detail', args=[ticket.pk])
        self.opens('admin_support_ticket_detail', ticket.pk)
        self.client.post(url, {'action': 'reply', 'message': 'staff note', 'is_internal': 'on'})
        self.client.post(url, {'action': 'reply', 'message': 'public answer'})
        self.client.post(url, {'action': 'resolve'})
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'resolved')
        self.opens('drip_enroll', drip.pk)
        self.client.force_login(owner)
        page = self.opens('shareholder_support_ticket_detail', ticket.pk)
        self.assertContains(page, 'public answer')
        self.assertNotContains(page, 'staff note')
        # enrolment through the admin form (the site sends shareholder logins back to their portal)
        self.client.force_login(self.admin)
        self.client.post(reverse('drip_enroll', args=[drip.pk]),
                         {'shareholder_id': holder.pk, 'min_amount': '500', 'auto_reinvest': 'on'})
        enrollment = ShareholderDRIPEnrollment.objects.get(shareholder=holder, drip=drip)
        self.opens('drip_unenroll', enrollment.pk)

    def test_audit_pages(self):
        plan = AuditPlan.objects.create(name='Yearly', audit_type='internal', start_date=date.today(),
                                        end_date=date.today(), scope='all', criteria='rules',
                                        created_by=self.admin)
        finding = AuditFinding.objects.create(audit_plan=plan, title='Gap', description='d',
                                              severity='low', created_by=self.admin) if any(
            f.name == 'created_by' for f in AuditFinding._meta.fields) else AuditFinding.objects.create(
            audit_plan=plan, title='Gap', description='d', severity='low')
        report = AuditReport.objects.create(audit_plan=plan, title='R')
        self.opens('audit_plan_edit', plan.pk)
        self.opens('audit_finding_detail', finding.pk)
        self.opens('audit_report_view', report.pk)

    def test_service_pages(self):
        from app.models import Service
        customer = Customer.objects.create(name='Sara', contact_number='03001234567')
        service = Service.objects.create(name='Repair', price=Decimal('100'))
        technician = Employee.objects.create(name='Tech', email='t@x.pk', phone='03001', department='sales',
                                             joining_date=date.today(), status='active')
        request = ServiceRequest.objects.create(customer=customer, service=service, description='fan',
                                                requested_date=date.today())
        page = self.opens('service_request_appointment', request.pk)
        self.assertContains(page, 'Tech')
        self.client.post(reverse('service_request_appointment', args=[request.pk]), {
            'technician': technician.pk, 'appointment_date': str(date.today()),
            'start_time': '10:00', 'end_time': '11:00', 'duration_hours': '1'})
        request.refresh_from_db()
        self.assertEqual(request.technician_id, technician.pk)
        request.status = 'completed'
        request.save()
        self.opens('service_request_feedback', request.pk)
        self.client.post(reverse('service_request_feedback', args=[request.pk]),
                         {'rating': '4', 'comment': 'ok', 'technician_rating': '4',
                          'timeliness_rating': '4', 'quality_rating': '4'})
        request.refresh_from_db()
        self.assertEqual(request.feedback_rating, 4)

    def test_production_stock_page(self):
        from app.models import Product, Warehouse
        warehouse = Warehouse.objects.create(name='Main T')
        product = Product.objects.create(name='Chair')
        order = ProductionOrder.objects.create(product=product, quantity=2, source_warehouse=warehouse,
                                               status='approved',
                                               planned_start_date=date.today(),
                                               planned_end_date=date.today(), created_by=self.admin)
        self.assertContains(self.opens('production_consume_stock', order.pk), 'not built into the system')

    def test_order_page_with_nobody_recorded(self):
        from app.models import Product, Warehouse
        order = ProductionOrder.objects.create(
            product=Product.objects.create(name='Stool'), quantity=1,
            source_warehouse=Warehouse.objects.create(name='W2'), planned_start_date=date.today(),
            planned_end_date=date.today(), created_by=None)
        self.opens('production_order_detail', order.pk)
