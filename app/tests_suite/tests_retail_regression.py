"""
Wholesale Step 9: purane RETAIL flow ka chhota regression test.

  shop order -> vendor accept -> ready -> rider/vendor delivered -> auto invoice (poora paid)
Wholesale ke naye qaide (partial invoice, due date, approval) retail ko nahi chheerne chahiye.

Run:  python manage.py test app.tests_suite.tests_retail_regression

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle to wahan theek kar lein; asal cheez assertions hain.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from app.customer import store_orders
from app.models import (Customer, Inventory, Product, Sale, SaleOrder, SaleOrderItem, StockBatch, Vendor,
                        VendorProfile, Warehouse)

D = Decimal


class RetailRegression(TestCase):
    def setUp(self):
        self.rider = User.objects.create_user('rider1', password='x')
        vuser = User.objects.create_user('vend', password='x')
        vendor = Vendor(name='Store A', contact_number='03001110000')
        vendor._skip_notify = True
        vendor.save()
        self.vendor = vendor
        VendorProfile.objects.create(vendor=vendor, user=vuser, business_name='Store A', is_approved=True)
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Rice')
        StockBatch.add_batch(self.p, 100, 40, warehouse=self.wh)
        Inventory.update_stock(self.p, 100, self.wh)
        self.cust = Customer.objects.create(name='Walk-in', customer_code='R-001')        # retail, credit_days 0

    def order(self, qty=2, price='50'):
        o = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, status='pending', vendor=self.vendor,
                                     order_source='retail_portal', payment_method='cod')
        SaleOrderItem.objects.create(order=o, product=self.p, qty=qty, price=D(price))
        return o

    def test_vendor_accept_ready_delivered_makes_full_paid_auto_invoice(self):
        o = self.order()
        store_orders.apply_vendor_action(o, 'accept', user=self.rider, prep_minutes=10)
        self.assertEqual(o.status, 'confirmed')
        store_orders.apply_vendor_action(o, 'ready', user=self.rider)
        self.assertEqual(o.status, 'ready')
        store_orders.apply_vendor_action(o, 'delivered', user=self.rider)      # rider portal bhi yahi action chalata hai
        o.refresh_from_db()
        self.assertEqual(o.status, 'invoiced')
        sale = o.converted_to_sale
        self.assertIsNotNone(sale)
        self.assertEqual(sale.bill_no, f'INV-{o.order_no}')                    # partial wala '-1' nahi
        self.assertEqual(sale.paid, sale.total_amount())                       # poora paid
        self.assertEqual(sale.total_amount(), D('100.00'))
        self.assertIsNone(sale.due_date)                                       # retail: credit_days 0
        self.assertEqual(Inventory.objects.get(product=self.p, warehouse=self.wh).stock, 98)
        self.assertEqual(Sale.objects.filter(customer=self.cust).count(), 1)

    def test_vendor_reject_cancels_with_reason(self):
        o = self.order()
        code = next(iter(store_orders.REJECT_REASON_LABELS))
        if code == 'other':
            code = [c for c in store_orders.REJECT_REASON_LABELS if c != 'other'][0]
        store_orders.apply_vendor_action(o, 'reject', user=self.rider, reason_code=code)
        o.refresh_from_db()
        self.assertEqual(o.status, 'cancelled')
        self.assertTrue(o.reject_reason)

    def test_retail_order_not_forced_into_wholesale_approval(self):
        o = self.order()
        self.assertNotEqual(o.order_source, 'wholesale_portal')
        from app.utils.order_approval import ApprovalError, approve_order
        with self.assertRaises(ApprovalError):                                  # approve sirf wholesale portal ka
            approve_order(o, self.rider)
        o.refresh_from_db()
        self.assertEqual(o.status, 'pending')
