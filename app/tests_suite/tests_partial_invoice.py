"""
Wholesale Step 7: invoice sirf bheji hui qty ka (partial invoice).

Run:  python manage.py test app.tests_suite.tests_partial_invoice

NOTE: Django project is jagah maujood nahi tha, is liye ye tests chalaye nahi gaye. Agar setUp ki kisi
line par field ka naam alag nikle to wahan theek kar lein.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app.models import (Customer, DeliveryChallan, Inventory, Product, Sale, SaleOrder, SaleOrderItem,
                        StockBatch, Warehouse)
from app.utils.challan_dispatch import create_challan
from app.utils.order_invoicing import InvoiceError, convert_order, invoice_challan

D = Decimal


class PartialInvoiceTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.wh = Warehouse.objects.create(name='Main')
        self.p = Product.objects.create(name='Urea')
        StockBatch.add_batch(self.p, 300, 60, warehouse=self.wh)
        Inventory.update_stock(self.p, 300, self.wh)
        self.cust = Customer.objects.create(name='Small Shop', customer_code='W-001', customer_type='wholesale')
        self.order = SaleOrder.objects.create(customer=self.cust, warehouse=self.wh, status='confirmed',
                                              order_source='wholesale_portal', advance_payment=D('1000'))
        self.item = SaleOrderItem.objects.create(order=self.order, product=self.p, qty=100, price=D('85'))

    def stock(self):
        return Inventory.objects.get(product=self.p, warehouse=self.wh)

    def two_challans(self):
        c1 = create_challan(self.order, self.staff, {self.p.pk: 60})
        c2 = create_challan(self.order, self.staff, {self.p.pk: 40})
        return c1, c2

    def test_two_challans_two_invoices_stock_and_advance(self):
        c1, c2 = self.two_challans()
        s1 = invoice_challan(c1, self.staff)
        self.order.refresh_from_db()
        self.assertEqual(s1.bill_no, f'INV-{self.order.order_no}-1')
        self.assertEqual(s1.total_amount(), D('5100.00'))            # 60 x 85
        self.assertEqual(s1.paid, D('1000.00'))                      # advance sirf pehle par
        self.assertEqual(self.stock().stock, 240)
        self.assertEqual(self.order.status, 'partially_delivered')   # abhi sab invoice nahi
        self.assertIsNone(self.order.converted_to_sale)

        s2 = invoice_challan(c2, self.staff)
        self.order.refresh_from_db()
        self.assertEqual(s2.bill_no, f'INV-{self.order.order_no}-2')
        self.assertEqual(s2.total_amount(), D('3400.00'))            # 40 x 85
        self.assertEqual(s2.paid, D('0.00'))                         # udhaar
        self.assertEqual(self.stock().stock, 200)                    # kul 100 kam
        self.assertEqual(self.order.status, 'invoiced')
        self.assertEqual(self.order.converted_to_sale, s2)

    def test_challan_not_invoiced_twice(self):
        c1, _ = self.two_challans()
        invoice_challan(c1, self.staff)
        with self.assertRaises(InvoiceError):
            invoice_challan(c1, self.staff)
        self.assertEqual(Sale.objects.count(), 1)

    def test_order_convert_invoices_only_uninvoiced_challans(self):
        c1 = create_challan(self.order, self.staff, {self.p.pk: 60})
        sale = convert_order(self.order, self.staff)
        self.assertEqual(sale.total_amount(), D('5100.00'))
        self.assertEqual(self.stock().stock, 240)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'partially_delivered')
        with self.assertRaises(InvoiceError):                        # naya challan nahi bana
            convert_order(self.order, self.staff)
        create_challan(self.order, self.staff, {self.p.pk: 40})
        convert_order(self.order, self.staff)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'invoiced')
        self.assertEqual(self.stock().stock, 200)

    def test_order_without_challan_invoices_whole_order_like_before(self):
        sale = convert_order(self.order, self.staff)
        self.assertEqual(sale.bill_no, f'INV-{self.order.order_no}')
        self.assertEqual(sale.total_amount(), D('8500.00'))
        self.assertEqual(self.stock().stock, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'invoiced')

    def test_reserved_stock_drops_only_by_invoiced_qty(self):
        self.item.reserved = True
        self.item.save()
        inv = self.stock()
        inv.reserved_stock = 100
        inv.save()
        c1, c2 = self.two_challans()
        invoice_challan(c1, self.staff)
        self.assertEqual(self.stock().reserved_stock, 40)            # poora 100 nahi, sirf 60 kam
        invoice_challan(c2, self.staff)
        self.assertEqual(self.stock().reserved_stock, 0)

    def test_cancel_after_partial_invoice_releases_only_the_rest(self):
        self.item.reserved = True
        self.item.save()
        inv = self.stock()
        inv.reserved_stock = 150                                     # 100 is order ke + 50 kisi aur ke
        inv.save()
        c1, _ = self.two_challans()
        invoice_challan(c1, self.staff)                              # reserved 150 -> 90
        self.order.refresh_from_db()
        self.order.release_reservations()
        self.assertEqual(self.stock().reserved_stock, 50)            # dusre order ka 50 salamat

    def test_discount_split_across_invoices(self):
        self.order.discount_value = D('85')
        self.order.save()
        c1, c2 = self.two_challans()
        s1 = invoice_challan(c1, self.staff)
        s2 = invoice_challan(c2, self.staff)
        self.assertEqual(s1.discount_value + s2.discount_value, D('85.00'))

    # ---- views
    def test_view_converts_only_challan_qty(self):
        create_challan(self.order, self.staff, {self.p.pk: 60})
        self.client.force_login(self.staff)
        r = self.client.post(reverse('sale_order_convert_invoice', args=[self.order.pk]))
        self.assertEqual(r.status_code, 302)
        sale = Sale.objects.get()
        self.assertEqual(sale.total_amount(), D('5100.00'))

    def test_challan_view_converts_challan(self):
        c1, _ = self.two_challans()
        self.client.force_login(self.staff)
        self.client.post(reverse('challan_convert_to_sale', args=[c1.pk]))
        c1.refresh_from_db()
        self.assertTrue(c1.converted_to_sale)
        self.assertEqual(Sale.objects.count(), 1)

    def test_order_page_lists_invoices(self):
        c1, _ = self.two_challans()
        sale = invoice_challan(c1, self.staff)
        self.client.force_login(self.staff)
        r = self.client.get(reverse('sale_order_detail', args=[self.order.pk]))
        self.assertContains(r, sale.bill_no)
