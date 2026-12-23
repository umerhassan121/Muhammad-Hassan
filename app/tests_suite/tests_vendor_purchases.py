"""Vendor apni purchase: stock barhna, dobara submit, cancel, aur sirf owner ki ijazat."""
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.customer import vendor_books as books
from app.customer import vendor_statement as vs
from app.customer import vendor_stock
from app.customer.vendor_profit import build_profit
from app.customer.views_vendor_portal import _stock_warehouse
from app.models import (Customer, Inventory, Product, Sale, SaleItem, StockBatch, Vendor, VendorExpense, VendorProfile, VendorPurchase,
                        VendorStaff, SaleRetrn, SaleRetrnItem)


class Base(TestCase):
    def setUp(self):
        # Login record wala khula masla (MAJOR 3) in tests se alag hai.
        patcher = mock.patch('app.security.signals_security.track_login_attempt')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.profile = self.store('owner', 'Pizza Hub')
        self.other = self.store('other', 'Burger Hut')
        self.product = self.item(self.profile, 'Cola')
        self.url = reverse('vendor_purchases')

    def store(self, username, name):
        user = User.objects.create_user(username, f'{username}@x.com', 'pw12345!')
        return VendorProfile.objects.create(vendor=Vendor.objects.create(name=name, vendor_code=name[:6]),
                                            user=user, business_name=name, is_approved=True)

    def item(self, profile, name):
        return Product.objects.create(name=name, vendor=profile.vendor, price=Decimal('200'),
                                      approval_status='approved')

    def stock(self):
        row = Inventory.objects.filter(product=self.product, warehouse=_stock_warehouse()).first()
        return row.stock if row else 0

    def add(self, **kw):
        data = dict(product_id=self.product.pk, supplier='Haji Traders', qty='10', unit_cost='100')
        data.update(kw)
        return books.add_purchase(self.profile, self.profile.user, **data)


class PurchaseTests(Base):
    def test_purchase_saves_cost_and_raises_stock(self):
        row = self.add()
        self.assertEqual((row.supplier, row.unit_cost, row.total), ('Haji Traders', Decimal('100.00'), Decimal('1000.00')))
        self.assertEqual(self.stock(), 10)
        batch = StockBatch.objects.get(product=self.product)
        self.assertEqual(batch.selling_price, Decimal('200'))

    def test_same_request_twice_counts_once(self):
        self.add(request_key='abc')
        self.add(request_key='abc')
        self.assertEqual((VendorPurchase.objects.count(), self.stock()), (1, 10))

    def test_bad_input_changes_nothing(self):
        future = (timezone.localdate() + timedelta(days=1)).isoformat()
        for bad in ({'supplier': ' '}, {'qty': '-1'}, {'qty': 'abc'}, {'unit_cost': '0'}, {'unit_cost': 'NaN'},
                    {'purchase_date': future}, {'product_id': ''}):
            with self.assertRaises(books.BooksError, msg=bad):
                self.add(**bad)
        self.assertEqual((VendorPurchase.objects.count(), self.stock()), (0, 0))

    def test_other_vendors_product_is_refused(self):
        theirs = self.item(self.other, 'Burger')
        with self.assertRaises(books.BooksError):
            self.add(product_id=theirs.pk)
        self.assertEqual(VendorPurchase.objects.count(), 0)

    def test_cancel_lowers_stock_once(self):
        row = self.add()
        books.cancel_purchase(self.profile, row.pk)
        books.cancel_purchase(self.profile, row.pk)
        self.assertEqual(self.stock(), 0)

    def test_cancel_refused_when_goods_already_gone(self):
        row = self.add()
        Inventory.update_stock(self.product, -8, _stock_warehouse())
        with self.assertRaises(books.BooksError):
            books.cancel_purchase(self.profile, row.pk)
        row.refresh_from_db()
        self.assertIsNone(row.cancelled_at)
        self.assertEqual(self.stock(), 2)


class PageTests(Base):
    def post(self, **extra):
        data = {'product': self.product.pk, 'supplier': '<b>Ali</b>', 'qty': '5', 'unit_cost': '90', 'request_key': 'k1'}
        data.update(extra)
        return self.client.post(self.url, data)

    def test_owner_adds_from_page_and_text_is_escaped(self):
        self.client.force_login(self.profile.user)
        self.assertEqual(self.post().status_code, 302)
        page = self.client.get(self.url)
        self.assertContains(page, '&lt;b&gt;Ali&lt;/b&gt;')
        self.assertNotContains(page, '<b>Ali</b>')
        self.assertContains(self.client.get(reverse('vendor_dashboard')), self.url)

    def test_other_vendor_cannot_see_or_cancel(self):
        row = self.add(supplier='Secret Supplier')
        self.client.force_login(self.other.user)
        self.assertNotContains(self.client.get(self.url), 'Secret Supplier')
        self.client.post(reverse('vendor_purchase_cancel', args=[row.pk]))
        row.refresh_from_db()
        self.assertIsNone(row.cancelled_at)

    def test_staff_cannot_open(self):
        for role in ('manager', 'orders'):
            user = User.objects.create_user(role, f'{role}@x.com', 'pw12345!')
            VendorStaff.objects.create(user=user, store=self.profile, role=role, phone=f'0300{len(role):07d}')
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url).status_code, 302, role)
            self.assertEqual(self.post().status_code, 302, role)
        self.assertEqual(VendorPurchase.objects.count(), 0)

    def test_logged_out_is_sent_to_login(self):
        self.assertIn(reverse('vendor_login'), self.client.get(self.url).url)


class ExpenseTests(Base):
    def add_cost(self, **kw):
        data = dict(category='rent', amount='15000')
        data.update(kw)
        return books.add_expense(self.profile, self.profile.user, **data)

    def test_saves_and_same_request_counts_once(self):
        self.add_cost(request_key='e1')
        self.add_cost(request_key='e1')
        self.assertEqual([r.amount for r in VendorExpense.objects.all()], [Decimal('15000.00')])

    def test_bad_input_saves_nothing(self):
        future = (timezone.localdate() + timedelta(days=1)).isoformat()
        for bad in ({'category': 'x'}, {'amount': '0'}, {'amount': '-5'}, {'amount': 'abc'},
                    {'expense_date': future}, {'category': 'other', 'note': ' '}):
            with self.assertRaises(books.BooksError, msg=bad):
                self.add_cost(**bad)
        self.assertFalse(VendorExpense.objects.exists())

    def test_page_total_skips_cancelled_and_old_months(self):
        self.add_cost(amount='100')
        books.cancel_expense(self.profile, self.add_cost(amount='50').pk)
        self.add_cost(amount='999', expense_date=(timezone.localdate().replace(day=1) - timedelta(days=1)).isoformat())
        self.client.force_login(self.profile.user)
        page = self.client.get(reverse('vendor_expenses'))
        self.assertEqual(page.context['month_total'], Decimal('100'))
        self.assertContains(self.client.get(reverse('vendor_dashboard')), reverse('vendor_expenses'))

    def test_post_from_page(self):
        self.client.force_login(self.profile.user)
        r = self.client.post(reverse('vendor_expenses'), {'category': 'utility', 'amount': '2500', 'request_key': 'p1'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(VendorExpense.objects.get().category, 'utility')

    def test_other_vendor_and_staff_are_kept_out(self):
        row = self.add_cost(note='Secret note')
        self.client.force_login(self.other.user)
        self.assertNotContains(self.client.get(reverse('vendor_expenses')), 'Secret note')
        self.client.post(reverse('vendor_expense_cancel', args=[row.pk]))
        row.refresh_from_db()
        self.assertIsNone(row.cancelled_at)
        user = User.objects.create_user('mgr', 'mgr@x.com', 'pw12345!')
        VendorStaff.objects.create(user=user, store=self.profile, role='manager', phone='03001112222')
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('vendor_expenses')).status_code, 302)


class ProfitTests(Base):
    def sell(self, product, qty, when=None):
        customer = Customer.objects.create(name=f'c{Sale.objects.count()}', customer_code=f'C{Sale.objects.count()}')
        sale = Sale.objects.create(customer=customer, warehouse=_stock_warehouse(), created_by=self.profile.user,
                                   bill_no=f'B{Sale.objects.count()}')
        SaleItem.objects.create(sale=sale, product=product, qty=qty, price=Decimal('200'))
        if when:
            Sale.objects.filter(pk=sale.pk).update(sale_date=when)

    def report(self):
        today = timezone.localdate()
        return build_profit(self.profile, today.replace(day=1), today)

    def test_returned_goods_leave_the_average(self):
        self.add(qty='10', unit_cost='100')
        dear = self.add(qty='10', unit_cost='200')
        books.return_purchase(self.profile, self.profile.user, dear.pk, '10')
        self.sell(self.product, 5)
        self.assertEqual(self.report()['rows'][0]['avg_cost'], Decimal('100.00'))

    def test_profit_uses_average_cost_and_expenses(self):
        self.add(qty='10', unit_cost='100')
        self.add(qty='10', unit_cost='120')
        self.sell(self.product, 5)
        books.add_expense(self.profile, self.profile.user, 'rent', '50')
        r = self.report()
        self.assertEqual(r['cogs'], Decimal('550.00'))                        # 5 x average 110
        statement = vs.build_statement(self.profile, r['start'], r['end'])
        self.assertEqual(r['share'], statement['net'])                        # statement se match
        self.assertGreater(r['share'], 0)
        self.assertEqual(r['profit'], r['share'] - Decimal('550.00') - Decimal('50.00'))
        self.assertFalse(r['incomplete'])

    def test_item_without_purchase_is_not_guessed(self):
        self.add(qty='10', unit_cost='100')
        other = self.item(self.profile, 'Water')
        vendor_stock.adjust_stock(self.profile, other.pk, 'add', '10', warehouse=_stock_warehouse())
        self.sell(self.product, 1)
        self.sell(other, 2)
        r = self.report()
        water = [x for x in r['rows'] if x['name'] == 'Water'][0]
        self.assertIsNone(water['cost'])
        self.assertTrue(r['incomplete'])
        self.assertEqual(r['unknown_share'], water['share'])
        self.assertEqual(r['profit'], r['share'] - water['share'] - Decimal('100.00'))

    def test_cancelled_purchase_and_other_vendor_are_ignored(self):
        self.add(qty='10', unit_cost='100')
        books.cancel_purchase(self.profile, self.add(qty='10', unit_cost='900').pk)
        theirs = self.item(self.other, 'Burger')
        books.add_purchase(self.other, self.other.user, theirs.pk, 'X', '5', '10')
        self.sell(theirs, 1)
        self.sell(self.product, 1)
        r = self.report()
        self.assertEqual((r['cogs'], [x['name'] for x in r['rows']]), (Decimal('100.00'), ['Cola']))

    def test_page_csv_dates_and_permissions(self):
        self.product.name = '=HYPERLINK(1)'
        self.product.save()
        self.add()
        self.sell(self.product, 1)
        self.client.force_login(self.profile.user)
        self.assertContains(self.client.get(reverse('vendor_profit')), '=HYPERLINK(1)')
        body = self.client.get(reverse('vendor_profit_export')).content.decode('utf-8-sig')
        self.assertIn("'=HYPERLINK(1)", body)
        self.assertEqual(self.client.get(reverse('vendor_profit'), {'from': 'abc'}).status_code, 302)
        self.assertContains(self.client.get(reverse('vendor_dashboard')), reverse('vendor_profit'))
        self.client.force_login(self.other.user)
        self.assertNotContains(self.client.get(reverse('vendor_profit')), 'HYPERLINK')
        user = User.objects.create_user('mgr2', 'm2@x.com', 'pw12345!')
        VendorStaff.objects.create(user=user, store=self.profile, role='manager', phone='03003334444')
        self.client.force_login(user)
        for name in ('vendor_profit', 'vendor_profit_export'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_return_amount_is_shown(self):
        self.add()
        self.sell(self.product, 3)
        sale = Sale.objects.get()
        back = SaleRetrn.objects.create(sale=sale, customer=sale.customer, warehouse=_stock_warehouse())
        SaleRetrnItem.objects.create(sale_return=back, product=self.product, qty=Decimal('1'), price=Decimal('200'))
        self.assertEqual(self.report()["returns"], Decimal("200.00"))


class PurchaseReturnTests(Base):
    def ret(self, row, qty, key=''):
        return books.return_purchase(self.profile, self.profile.user, row.pk, qty, key)

    def test_return_lowers_stock_and_due(self):
        row = self.add(bill_key='b1')
        self.ret(row, '3', 'k1')
        self.ret(row, '3', 'k1')                                   # wahi key: ek hi dafa
        self.assertEqual(self.stock(), 7)
        self.assertEqual(books.bill_totals(self.profile, ['b1'])['b1']['total'], Decimal('700.00'))
        self.assertEqual(books.supplier_dues(self.profile), [('Haji Traders', Decimal('700.00'))])

    def test_cannot_return_more_than_bought_or_in_stock(self):
        row = self.add()
        with self.assertRaises(books.BooksError):
            self.ret(row, '11')
        vendor_stock.adjust_stock(self.profile, self.product.pk, 'minus', Decimal('8'), reason='correction',
                                  warehouse=_stock_warehouse(), source='test')
        with self.assertRaises(books.BooksError):
            self.ret(row, '3')
        self.assertEqual((self.stock(), row.returns.count()), (2, 0))

    def test_returned_item_cannot_be_cancelled(self):
        row = self.add()
        self.ret(row, '1')
        with self.assertRaises(books.BooksError):
            books.cancel_purchase(self.profile, row.pk)
        self.assertEqual(self.stock(), 9)

    def test_other_vendor_cannot_return(self):
        row = self.add()
        with self.assertRaises(books.BooksError):
            books.return_purchase(self.other, self.other.user, row.pk, '1')
