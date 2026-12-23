"""Counter sale tests.  Run: python manage.py test app.tests_suite.tests_vendor_counter"""
import uuid
from decimal import Decimal

from app.customer.vendor_commission import vendor_earnings
from app.models import Inventory, VendorCounterSale
from app.tests_suite.tests_vendor_extras_api import ExtrasBase


class CounterTests(ExtrasBase):
    def sell(self, p, qty=2, **kw):
        data = {'client_uuid': str(uuid.uuid4()), 'payment_method': 'cash',
                'items': [{'product_id': p.pk, 'qty': qty, 'price': '100'}]}
        data.update(kw)
        return self.post('vendor_api_counter_sales', data)

    def stock(self, p):
        return Inventory.objects.get(product=p).stock

    def test_sale_reduces_stock_no_commission(self):
        p = self.product(stock=10)
        before = vendor_earnings(self.a.vendor)
        r = self.sell(p)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['sale']['total'], 200)
        self.assertEqual(self.stock(p), 8)
        self.assertEqual(vendor_earnings(self.a.vendor), before)

    def test_default_price_not_discounted_twice(self):
        p = self.product(stock=10, price=Decimal('90'), discount_percentage=10)
        r = self.sell(p, items=[{'product_id': p.pk, 'qty': 1}])
        self.assertEqual(r.json()['sale']['total'], float(p.price))

    def test_double_submit(self):
        p, key = self.product(stock=10), str(uuid.uuid4())
        self.sell(p, client_uuid=key)
        self.assertTrue(self.sell(p, client_uuid=key).json()['duplicate'])
        self.assertEqual((self.stock(p), VendorCounterSale.objects.count()), (8, 1))

    def test_short_stock_rolls_back_all(self):
        p, q = self.product(stock=10), self.product(stock=1)
        r = self.sell(p, items=[{'product_id': p.pk, 'qty': 1, 'price': 10},
                                {'product_id': q.pk, 'qty': 5, 'price': 10}])
        self.assertEqual(r.json()['code'], 'no_stock')
        self.assertEqual((self.stock(p), VendorCounterSale.objects.count()), (10, 0))

    def test_other_vendor_product(self):
        self.assertEqual(self.sell(self.product(profile=self.b)).status_code, 404)

    def test_udhaar_pay_cancel(self):
        p = self.product(stock=10)
        self.assertEqual(self.sell(p, payment_method='udhaar').json()['code'], 'need_customer')
        cid = self.post('vendor_api_counter_customers', {'name': 'Aslam'}).json()['customer']['id']
        sid = self.sell(p, payment_method='udhaar', customer_id=cid, paid=50).json()['sale']['id']
        pay = {'client_uuid': str(uuid.uuid4()), 'amount': 100}
        self.post('vendor_api_counter_customer_pay', pay, args=[cid])
        r = self.post('vendor_api_counter_customer_pay', pay, args=[cid])
        self.assertEqual(r.json()['customer']['balance'], 50)
        for _ in range(2):
            self.assertEqual(self.post('vendor_api_counter_sale_cancel', {}, args=[sid]).status_code, 200)
        self.assertEqual(self.stock(p), 10)

    def test_reports(self):
        p = self.product(stock=10, purchase_rate=Decimal('60'))
        before = self.get('vendor_api_sales').json()
        self.sell(p)
        sid = self.sell(p, qty=1).json()['sale']['id']
        self.post('vendor_api_counter_sale_cancel', {}, args=[sid])
        after = self.get('vendor_api_sales').json()
        self.assertEqual((after['counter']['count'], after['counter']['total']), (1, 200))
        self.assertEqual(after['summary'], before['summary'])
        self.assertEqual(self.get('vendor_api_sales_statement').json()['counter_days'][0]['total'], 200)
        csv = self.get('vendor_api_sales_export').content.decode('utf-8-sig')
        self.assertEqual(csv.count('Counter'), 1)
        pdf = self.get('vendor_api_sales_export', qs='?format=pdf')
        self.assertEqual(pdf.status_code, 200)
        r = self.get('vendor_api_profit').json()
        self.assertEqual((r['counter_profit'], r['profit']), (80, 80))
