"""
Wholesale Step 8: udhaar, due date, overdue report, Mera Khata, statement.

Run:  python manage.py test app.tests_suite.tests_overdue_khata

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle to wahan theek kar lein.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils.timezone import localdate, now

from app.models import (Customer, CustomerPayment, CustomerProfile, DeliveryChallan, Inventory, Product,
                        Sale, SaleItem, SaleOrder, SaleOrderItem, StockBatch, Warehouse)
from app.utils.challan_dispatch import create_challan
from app.utils.customer_statement import build_statement
from app.utils.order_invoicing import invoice_challan
from app.utils.overdue import group_by_customer, overdue_invoices
from app.utils.whatsapp_utils import WhatsAppBulkSender

D = Decimal


class DueDateAndOverdueTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 500, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 500, self.wh)
        self.cust = Customer.objects.create(name='Small Shop', customer_code='W-001', customer_type='wholesale',
                                            credit_days=15, contact_number='03001234567')

    def sale(self, customer=None, qty=10, price=100, paid=0, days_ago=0, bill='B1'):
        c = customer or self.cust
        s = Sale.objects.create(warehouse=self.wh, customer=c, bill_no=bill, paid=D(paid),
                                sale_date=now() - timedelta(days=days_ago), created_by=self.staff)
        SaleItem.objects.create(sale=s, product=self.p, qty=qty, price=D(price))
        return s

    # ---- due_date
    def test_due_date_is_sale_date_plus_credit_days(self):
        s = self.sale(days_ago=0)
        self.assertEqual(s.due_date, localdate() + timedelta(days=15))

    def test_zero_credit_days_no_due_date(self):
        retail = Customer.objects.create(name='Walk-in', customer_code='R-001')
        self.assertIsNone(self.sale(customer=retail, bill='R1').due_date)

    def test_explicit_due_date_not_overwritten_and_resave_keeps_it(self):
        s = Sale.objects.create(warehouse=self.wh, customer=self.cust, bill_no='B9', created_by=self.staff,
                                due_date=date(2030, 1, 1))
        self.assertEqual(s.due_date, date(2030, 1, 1))
        self.cust.credit_days = 40
        self.cust.save()
        s.save()
        s.refresh_from_db()
        self.assertEqual(s.due_date, date(2030, 1, 1))

    def test_partial_invoice_from_step7_gets_due_date(self):
        order = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, status='confirmed',
                                         order_source='wholesale_portal')
        SaleOrderItem.objects.create(order=order, product=self.p, qty=100, price=D('85'))
        ch = create_challan(order, self.staff, {self.p.pk: 60})
        sale = invoice_challan(ch, self.staff)
        self.assertEqual(sale.due_date, localdate() + timedelta(days=15))

    # ---- overdue report data
    def test_old_invoice_is_overdue_with_days_late(self):
        self.sale(days_ago=20, bill='OLD')            # due = 5 din pehle
        self.sale(days_ago=1, bill='NEW')             # abhi due nahi
        rows = overdue_invoices()
        self.assertEqual([r['bill_no'] for r in rows], ['OLD'])
        self.assertEqual(rows[0]['days_late'], 5)
        self.assertEqual(rows[0]['balance'], D('1000.00'))

    def test_paid_invoice_not_overdue(self):
        self.sale(days_ago=60, paid=1000, bill='PAID')
        self.assertEqual(overdue_invoices(), [])

    def test_balance_after_discount_and_part_payment(self):
        s = self.sale(days_ago=30, paid=300, bill='P')
        s.discount_value = D('100')
        s.save()
        self.assertEqual(overdue_invoices()[0]['balance'], D('600.00'))

    def test_group_by_customer_totals(self):
        other = Customer.objects.create(name='Shop 2', customer_code='W-002', customer_type='wholesale',
                                        credit_days=10)
        self.sale(days_ago=30, bill='A', qty=1)
        self.sale(days_ago=40, bill='B', qty=2)
        self.sale(customer=other, days_ago=20, bill='C', qty=5)
        groups = group_by_customer(overdue_invoices())
        totals = {g['customer'].name: g['total'] for g in groups}
        self.assertEqual(totals, {'Small Shop': D('300.00'), 'Shop 2': D('500.00')})
        self.assertEqual(groups[0]['customer'].name, 'Small Shop')      # sab se zyada late pehle

    # ---- staff pages
    def test_report_page_and_whatsapp_link(self):
        self.sale(days_ago=30, bill='OLD')
        self.client.force_login(self.staff)
        r = self.client.get(reverse('overdue_invoices_report'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'OLD')
        self.assertContains(r, 'https://wa.me/')

    def test_report_requires_login(self):
        r = self.client.get(reverse('overdue_invoices_report'))
        self.assertEqual(r.status_code, 302)

    def test_overdue_links_no_phone(self):
        self.cust.contact_number = ''
        self.cust.save()
        self.sale(days_ago=30)
        res = WhatsAppBulkSender.generate_overdue_links()
        self.assertEqual((len(res['links']), len(res['no_phone'])), (0, 1))

    # ---- statement
    def test_statement_running_balance_matches_customer_balance(self):
        s1 = self.sale(days_ago=30, qty=10, paid=200, bill='S1')        # 1000, advance 200
        self.sale(days_ago=10, qty=5, bill='S2')                         # 500
        CustomerPayment.objects.create(customer=self.cust, sale=s1, amount=D('300'), payment_date=now())
        s1.paid += D('300')
        s1.save()
        st = build_statement(self.cust)
        self.assertEqual(st['closing'], D('1000.00'))                   # 1500 bill - 200 advance - 300 payment
        self.assertEqual(st['closing'], self.cust.adjusted_outstanding_balance())
        self.assertEqual(st['outstanding_now'], D('1000.00'))
        kinds = [l['kind'] for l in st['lines']]
        self.assertIn('advance', kinds)
        self.assertIn('payment', kinds)

    def test_statement_date_range_has_opening_balance(self):
        self.sale(days_ago=30, qty=10, bill='S1')
        self.sale(days_ago=2, qty=5, bill='S2')
        st = build_statement(self.cust, date_from=localdate() - timedelta(days=5))
        self.assertEqual(st['opening'], D('1000.00'))
        self.assertEqual(len(st['lines']), 1)
        self.assertEqual(st['closing'], D('1500.00'))

    def test_staff_statement_print_page(self):
        self.sale(days_ago=3, bill='S1')
        self.client.force_login(self.staff)
        r = self.client.get(reverse('customer_statement_print', args=[self.cust.pk]) + '?from=bad-date')
        self.assertEqual(r.status_code, 200)                              # ghalat tareekh se crash nahi
        self.assertContains(r, 'S1')


class MyKhataTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 500, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 500, self.wh)
        self.shop, self.shop_user = self.make('W-001', 'wholesale', 'shop1', limit=50000, days=15)
        self.other, self.other_user = self.make('W-002', 'wholesale', 'shop2', limit=0, days=0)
        self.retail, self.retail_user = self.make('R-001', 'retail', 'walkin')

    def make(self, code, ctype, username, limit=0, days=0):
        cust = Customer.objects.create(name=username, customer_code=code, customer_type=ctype,
                                       credit_limit=D(limit), credit_days=days)
        user = User.objects.create_user(username, password='x')
        CustomerProfile.objects.create(customer=cust, user=user)
        return cust, user

    def invoice(self, cust, bill, qty, days_ago=0, paid=0):
        s = Sale.objects.create(warehouse=self.wh, customer=cust, bill_no=bill, paid=D(paid),
                                sale_date=now() - timedelta(days=days_ago), created_by=self.staff)
        SaleItem.objects.create(sale=s, product=self.p, qty=qty, price=D('100'))
        return s

    def test_khata_shows_limit_outstanding_and_own_invoices_only(self):
        self.invoice(self.shop, 'MINE-1', 10, days_ago=30)
        self.invoice(self.other, 'THEIRS-1', 7)
        CustomerPayment.objects.create(customer=self.other, amount=D('50'), payment_date=now())
        self.client.force_login(self.shop_user)
        r = self.client.get(reverse('wh_khata'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'MINE-1')
        self.assertNotContains(r, 'THEIRS-1')
        self.assertEqual(r.context['outstanding'], D('1000.00'))
        self.assertEqual(r.context['credit_limit'], D('50000.00'))
        self.assertEqual(r.context['credit_available'], D('49000.00'))
        self.assertEqual(r.context['overdue_total'], D('1000.00'))        # 30 din purana, 15 din credit
        self.assertEqual(len(list(r.context['payments'])), 0)             # dusre ki payment nahi

    def test_khata_ignores_customer_id_in_url(self):
        self.invoice(self.other, 'THEIRS-1', 7)
        self.client.force_login(self.shop_user)
        r = self.client.get(reverse('wh_khata') + f'?customer={self.other.pk}')
        self.assertNotContains(r, 'THEIRS-1')
        r = self.client.get(reverse('wh_statement') + f'?customer={self.other.pk}&customer_id={self.other.pk}')
        self.assertNotContains(r, 'THEIRS-1')

    def test_statement_only_own_data(self):
        self.invoice(self.shop, 'MINE-1', 10)
        self.invoice(self.other, 'THEIRS-1', 7)
        self.client.force_login(self.shop_user)
        r = self.client.get(reverse('wh_statement'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'MINE-1')
        self.assertNotContains(r, 'THEIRS-1')

    def test_retail_and_anonymous_redirected(self):
        for name in ('wh_khata', 'wh_statement'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)
        self.client.force_login(self.retail_user)
        for name in ('wh_khata', 'wh_statement'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_staff_report_not_open_to_customers(self):
        self.client.force_login(self.shop_user)
        r = self.client.get(reverse('overdue_invoices_report'))
        self.assertNotEqual(r.status_code, 200)
