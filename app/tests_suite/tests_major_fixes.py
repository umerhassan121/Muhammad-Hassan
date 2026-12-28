"""Major fixes: report pages khulte hain, bulk jor model methods ke barabar, login bina IP, offer price."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.urls import reverse

from app.models import (Customer, Inventory, LoginAttempt, Product, Purchase, PurchaseItem, Sale, SaleItem, StockBatch,
                        Vendor, Warehouse)
from app.utils import bulk_totals

PAGES = ['/reports/accounts-payable-aging/', '/reports/accounts-receivable-aging/', '/reports/ledger/payable-aging/',
         '/reports/ledger/receivable-aging/', '/reports/sales-tax-summary/', '/reports/stock-aging/',
         '/whatsapp/reminders/', '/drip/bulk-process/', '/admin/dashboard/sales-forecast/', '/admin/whatsapp/reminders/',
         '/admin/app/dividend/add/', '/admin/app/service/add/', '/admin/reports/range/pdf/', '/admin/app/product/',
         '/admin/app/sale/', '/reports/business-ratios/', '/bi/', '/reports/yearly-summary/',
         '/vendors/pricing-report/export/']


class Data(TestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser('boss', 'b@x.com', 'x')
        wh = Warehouse.objects.create(name='W')
        self.vendor = Vendor.objects.create(name='V', vendor_code='V1', opening_balance=Decimal('50'))
        Vendor.objects.create(name='V-empty', vendor_code='V2', opening_balance=Decimal('7'))
        self.customer = Customer.objects.create(name='C', customer_code='C1')
        Customer.objects.create(name='C-empty', customer_code='C2')
        products = [Product.objects.create(name=f'P{i}') for i in range(2)]
        bill = Purchase.objects.create(vendor=self.vendor, warehouse=wh, bill_no='B1', created_by=self.boss)
        for p in products:
            PurchaseItem.objects.create(purchase=bill, product=p, qty=10, price=Decimal('100'))
        sale = Sale.objects.create(customer=self.customer, warehouse=wh, bill_no='S1', created_by=self.boss,
                                   discount_value=Decimal('5'), paid=Decimal('20'))
        for p in products:
            SaleItem.objects.create(sale=sale, product=p, qty=2, price=Decimal('150'))

    def test_bulk_totals_match_model_methods(self):
        self.assertEqual(bulk_totals.customer_balances(),
                         {c.pk: c.adjusted_outstanding_balance() for c in Customer.objects.all()})
        self.assertEqual(bulk_totals.vendor_balances(),
                         {v.pk: v.outstanding_balance() for v in Vendor.objects.all()})
        self.assertTrue(StockBatch.objects.exists())
        self.assertEqual(bulk_totals.inventory_value(), sum(i.stock_value() for i in Inventory.objects.all()))

    def test_report_pages_open(self):
        self.client.force_login(self.boss)
        for url in PAGES:
            self.assertEqual(self.client.get(url).status_code, 200, url)


class LoginWithoutIpTests(TestCase):
    def test_login_recorded_without_ip(self):
        from app.utils.security import track_login_attempt
        track_login_attempt('nobody', '', 'ua', False)
        self.assertEqual(LoginAttempt.objects.get().ip_address, '0.0.0.0')


class PriceAndInputTests(TestCase):
    """Discount sirf ek dafa lage (batch ho ya na ho)."""

    def setUp(self):
        from app.models import Product
        self.p = Product.objects.create(name='Disc', price=Decimal('200'), discount_percentage=Decimal('10'),
                                        is_active=True, approval_status='approved')

    def test_discount_once_without_batch(self):
        from app.customer.views_customer_portal import get_product_final_price
        self.p.refresh_from_db()
        self.assertEqual(self.p.price, Decimal('180'))
        self.assertEqual(get_product_final_price(self.p), Decimal('180'))

    def test_discount_once_with_batch(self):
        from app.customer.views_customer_portal import get_product_final_price
        from app.models import StockBatch, Warehouse
        StockBatch(product=self.p, qty=5, remaining_qty=5, price=Decimal('150'),
                   warehouse=Warehouse.objects.create(name='Main'), selling_price=Decimal('200')).save()
        self.assertEqual(get_product_final_price(self.p), Decimal('180'))


class BalanceTests(TestCase):
    """2 item wale bill par paid / discount sirf ek dafa ghate: model, reports aur lists sab mein."""

    def setUp(self):
        self.boss = User.objects.create_superuser('boss2', 'b@x.com', 'x')
        w = Warehouse.objects.create(name='Main')
        p = Product.objects.create(name='Maal', price=Decimal('100'))
        StockBatch.add_batch(p, 100, 10, warehouse=w)
        Inventory.update_stock(p, 100, w)
        self.c = Customer.objects.create(name='Gahak')
        self.v = Vendor.objects.create(name='Supplier', opening_balance=Decimal('5'))
        sale = Sale.objects.create(customer=self.c, warehouse=w, bill_no='S1', paid=Decimal('50'),
                                   discount_value=Decimal('10'), created_by=self.boss)
        pur = Purchase.objects.create(vendor=self.v, warehouse=w, bill_no='P1', paid=Decimal('50'))
        p2 = Product.objects.create(name='Maal 2', price=Decimal('100'))
        StockBatch.add_batch(p2, 100, 10, warehouse=w)
        Inventory.update_stock(p2, 100, w)
        for prod in (p, p2):
            SaleItem.objects.create(sale=sale, product=prod, qty=1, price=Decimal('100'))
            PurchaseItem.objects.create(purchase=pur, product=prod, qty=1, price=Decimal('100'))
        self.client.force_login(self.boss)

    def test_model_balances(self):
        self.assertEqual(self.c.adjusted_outstanding_balance(), Decimal('140'))   # 200 - 10 - 50
        self.assertEqual(self.v.outstanding_balance(), Decimal('155'))            # 5 + 200 - 50
        self.assertEqual(bulk_totals.customer_balances()[self.c.pk], Decimal('140'))
        self.assertEqual(bulk_totals.vendor_balances()[self.v.pk], Decimal('155'))

    def test_next_bill_remembers_right_previous_balance(self):
        nxt = Sale.objects.create(customer=self.c, warehouse=Warehouse.objects.first(), bill_no='S2')
        self.assertEqual(nxt.previous_balance, Decimal('140'))

    def _page(self, name, *args):
        r = self.client.get(reverse(name, args=args))
        self.assertEqual(r.status_code, 200, name)
        return r

    def test_lists_and_ledgers(self):
        row = self._page('customer_list').context['page_obj'][0]
        self.assertEqual((row.total_paid, row.total_discount, row.outstanding),
                         (Decimal('50'), Decimal('10'), Decimal('140')))
        row = self._page('vendor_list').context['page_obj'][0]
        self.assertEqual((row.total_paid, row.outstanding), (Decimal('50'), Decimal('155')))
        self.assertEqual(self._page('customer_ledger', self.c.pk).context['total_paid'], Decimal('50'))
        self.assertEqual(self._page('vendor_ledger', self.v.pk).context['total_paid'], Decimal('50'))
        self.assertEqual(self._page('sale_list').context['total_paid'], Decimal('50'))

    def test_report_totals(self):
        ctx = self._page('reports_dashboard').context
        self.assertEqual((ctx['total_customer_outstanding'], ctx['total_vendor_outstanding']),
                         (Decimal('140'), Decimal('155')))     # khate wala hi number
        self.assertEqual(self._page('business_health').context['total_customer_outstanding'], Decimal('140'))
        self.assertEqual(self._page('sale_list').context['total_amount'], Decimal('200'))
        for name in ('customer_outstanding_report', 'sale_list', 'sales_summary_report'):
            self.assertEqual(self._page(name).context['total_outstanding'], Decimal('140'), name)
        self.assertEqual(self._page('customer_ledger', self.c.pk).context['total_outstanding'], Decimal('140'))
        self.assertEqual(self._page('sales_summary_report').context['total_paid'], Decimal('50'))
        self.assertEqual(self._page('profit_loss_report').context['total_discount'], Decimal('10'))
        emp = list(self._page('employee_performance_report').context['employee_sales'])[0]
        self.assertEqual((emp['total_discount'], emp['sale_count']), (Decimal('10'), 1))
        row = self._page('vendor_wise_report').context['vendor_data'][0]
        self.assertEqual((row['total_purchases'], row['total_paid']), (Decimal('200'), Decimal('50')))


class DuplicateOrderTests(TestCase):
    def test_only_same_cart_is_duplicate(self):
        from app.customer import store_orders
        from app.models import SaleOrder, SaleOrderItem
        w = Warehouse.objects.create(name='Main')
        c = Customer.objects.create(name='Zara')
        p = Product.objects.create(name='Rice', price=Decimal('100'))
        o = SaleOrder.objects.create(customer=c, warehouse=w, status='pending', order_no='WEB-D1')
        SaleOrderItem.objects.create(order=o, product=p, qty=2, price=Decimal('100'))
        cart = lambda q: {str(p.pk): {'product_id': p.pk, 'quantity': q}}
        self.assertEqual(store_orders.recent_duplicate(c, cart(2)), o)      # double click
        self.assertEqual(store_orders.recent_duplicate(c, {}), o)           # cart pehli dafa mein khali ho chuka
        self.assertIsNone(store_orders.recent_duplicate(c, cart(3)))        # naya order


class MiddlewareOnTests(TestCase):
    def test_headers_and_audit_row(self):
        from app.models import AccessLog
        boss = User.objects.create_superuser('boss3', 'c@x.com', 'x')
        self.client.force_login(boss)
        r = self.client.get('/reports/')
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')
        self.assertIn('microphone=(self)', r['Permissions-Policy'])
        self.assertNotIn('Strict-Transport-Security', self.client.get('/reports/', secure=True))
        self.client.post('/security/change-password/', {'current_password': 'x'})
        self.assertTrue(AccessLog.objects.filter(user=boss).exists())


class TokenLoginTests(TestCase):
    """App login: sahi password ke baad pichli ghaltiyan na jurti rahein."""

    def test_success_clears_old_failures(self):
        from django.core.cache import cache
        from app.models import CustomerProfile, SecuritySettings
        from axes.models import AccessAttempt
        s = SecuritySettings.get_settings()
        s.max_login_attempts = 1000
        s.save()
        u = User.objects.create_user('tok', password='Secret-pass-77')
        c = Customer.objects.create(name='Tok', contact_number='+923001234567')
        CustomerProfile.objects.create(customer=c, user=u)
        go = lambda pw: self.client.post(reverse('customer_api_login'), {'phone': '03001234567', 'password': pw})
        cache.clear()
        for _ in range(3):
            self.assertEqual(go('wrong').status_code, 401)
        self.assertEqual(go('Secret-pass-77').status_code, 200)
        self.assertFalse(AccessAttempt.objects.filter(username='tok').exists())


class IpBlockTests(TestCase):
    """Ek account ki ghaltiyan poore IP ko band na karein; kai accounts try hon to block ho."""

    def test_one_account_does_not_block_ip_but_spraying_does(self):
        from app.models import IPBlacklist, SecuritySettings
        from app.utils.security import track_login_attempt
        s = SecuritySettings.get_settings()
        s.max_login_attempts = 5
        s.save()
        for _ in range(8):
            track_login_attempt('zara', '39.40.1.1', 'app', False, 'bad')
        self.assertFalse(IPBlacklist.objects.filter(ip_address='39.40.1.1').exists())
        track_login_attempt('bilal', '39.40.1.1', 'app', False, 'bad')
        track_login_attempt('admin', '39.40.1.1', 'app', False, 'bad')
        self.assertTrue(IPBlacklist.objects.filter(ip_address='39.40.1.1', is_active=True).exists())
        for _ in range(30):
            track_login_attempt('one', '39.40.2.2', 'bot', False, 'bad')
        self.assertTrue(IPBlacklist.objects.filter(ip_address='39.40.2.2').exists())
