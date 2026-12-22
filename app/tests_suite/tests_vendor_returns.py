"""Sale wapsi par vendor ka hissa kam hona: statement, balance, payout, profit."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from app.customer import vendor_statement as vs
from app.customer.payout_requests import withdrawable
from app.customer.vendor_commission import vendor_earnings
from app.customer.vendor_profit import build_profit
from app.models import (Customer, OrderDeal, Sale, SaleItem, SaleOrder, SaleRetrn, SaleRetrnItem, VendorPayout)
from .tests_vendor_purchases import Base


class ReturnTests(Base):
    def setUp(self):
        super().setUp()
        self.add(qty='20', unit_cost='100')          # stock aur khareed qeemat
        self.sale = self.sell(4)
        self.full = vendor_earnings(self.profile.vendor)

    def sell(self, qty, when=None):
        n = Sale.objects.count()
        customer = Customer.objects.create(name=f'c{n}', customer_code=f'C{n}')
        sale = Sale.objects.create(customer=customer, warehouse=self.warehouse(), created_by=self.profile.user,
                                   bill_no=f'B{n}')
        SaleItem.objects.create(sale=sale, product=self.product, qty=qty, price=Decimal('200'))
        if when:
            Sale.objects.filter(pk=sale.pk).update(sale_date=when)
            sale.refresh_from_db()
        return sale

    def warehouse(self):
        from app.customer.views_vendor_portal import _stock_warehouse
        return _stock_warehouse()

    def give_back(self, sale, qty, when=None):
        ret = SaleRetrn.objects.create(sale=sale, customer=sale.customer, bill_no='R1',
                                       sale_return_date=when or timezone.now())
        SaleRetrnItem.objects.create(sale_return=ret, product=self.product, qty=Decimal(qty), price=Decimal('200'))
        return ret

    def month(self):
        today = timezone.localdate()
        return today.replace(day=1), today

    def test_quarter_return_reduces_balance_and_statement(self):
        self.give_back(self.sale, '1')
        now = vendor_earnings(self.profile.vendor)
        for key in ('sales', 'payable', 'balance', 'commission'):
            self.assertEqual(now[key], (self.full[key] * 3 / 4).quantize(Decimal('0.01')), key)
        self.assertEqual(now['units'], 3)
        st = vs.build_statement(self.profile, *self.month())
        self.assertEqual((st['net'], st['closing'], st['sales']), (now['payable'], now['balance'], now['sales']))
        self.assertEqual(st['gross'] - st['deals'] - st['returns'], st['sales'])

    def test_full_return_leaves_nothing(self):
        self.give_back(self.sale, '4')
        now = vendor_earnings(self.profile.vendor)
        self.assertEqual((now['sales'], now['payable'], now['balance'], now['units']), (0, 0, 0, 0))
        self.assertEqual(withdrawable(self.profile.vendor)['available'], 0)

    def test_deleted_return_restores_share(self):
        ret = self.give_back(self.sale, '1')
        ret.delete()
        self.assertEqual(vendor_earnings(self.profile.vendor)['balance'], self.full['balance'])

    def test_bulk_void_rows_count(self):
        ret = SaleRetrn.objects.create(sale=self.sale, customer=self.sale.customer, bill_no='V1', notes='VOID | x')
        SaleRetrnItem.objects.bulk_create([SaleRetrnItem(sale_return=ret, product=self.product, qty=Decimal('4'),
                                                         price=Decimal('200'), total_amt=Decimal('800'))])
        self.assertEqual(vendor_earnings(self.profile.vendor)['balance'], 0)

    def test_hold_is_not_taken_twice_for_recent_return(self):
        old = self.sell(4, timezone.now() - timedelta(days=30))
        self.give_back(self.sale, '4')                       # nayi bikri poori wapas
        w = withdrawable(self.profile.vendor)
        per_sale = self.full['balance']
        self.assertEqual((w['held_recent'], w['available']), (0, per_sale))
        self.assertTrue(old.pk)

    def test_return_of_old_sale_counts_in_return_period(self):
        start, end = self.month()
        old = self.sell(4, timezone.now() - timedelta(days=70))
        self.give_back(old, '4')
        st = vs.build_statement(self.profile, start, end)
        self.assertEqual(st['net'], 0)                       # 4 nayi bikri - 4 purani wapsi
        self.assertEqual(st['closing'], vendor_earnings(self.profile.vendor)['balance'])

    def test_paid_then_returned_shows_minus_balance(self):
        VendorPayout.objects.create(vendor=self.profile.vendor, amount=self.full['balance'])
        self.give_back(self.sale, '4')
        self.assertEqual(vendor_earnings(self.profile.vendor)['balance'], -self.full['balance'])
        self.assertEqual(withdrawable(self.profile.vendor)['available'], 0)

    def test_deal_is_not_charged_twice(self):
        order = SaleOrder.objects.create(customer=self.sale.customer, vendor=self.profile.vendor, status='delivered',
                                         warehouse=self.warehouse(), converted_to_sale=self.sale)
        OrderDeal.objects.create(order=order, vendor=self.profile.vendor, title='B1G1', amount=Decimal('200'))
        self.give_back(self.sale, '4')
        now = vendor_earnings(self.profile.vendor)
        self.assertEqual((now['sales'], now['payable'], now['deals']), (0, 0, Decimal('200.00')))

    def test_profit_matches_statement_after_return(self):
        self.give_back(self.sale, '1')
        r = build_profit(self.profile, *self.month())
        st = vs.build_statement(self.profile, *self.month())
        self.assertEqual(r['share'], st['net'])
        self.assertEqual(r['cogs'], Decimal('300.00'))
        self.assertEqual(r['profit'], r['share'] - Decimal('300.00'))

    def test_other_vendor_untouched(self):
        theirs = self.item(self.other, 'Burger')
        self.give_back(self.sale, '4')
        self.assertEqual(vendor_earnings(self.other.vendor)['balance'], 0)
        self.assertTrue(theirs.pk)

    def test_pending_payout_cannot_be_paid_after_full_return(self):
        from django.contrib.auth.models import User
        from app.customer.payout_requests import PayoutError, mark_paid
        from app.models import VendorPayoutRequest
        req = VendorPayoutRequest.objects.create(vendor=self.profile.vendor, amount=self.full['balance'],
                                                 method='bank', account_no='PK00TEST12345678', account_title='x')
        self.give_back(self.sale, '4')
        admin = User.objects.create_superuser('boss', 'b@x.com', 'pw12345!')
        with self.assertRaises(PayoutError):
            mark_paid(req.pk, admin, 'TX1')
        self.assertFalse(VendorPayout.objects.exists())

    def test_partial_return_then_void_is_not_counted_twice(self):
        self.give_back(self.sale, '1')
        ret = SaleRetrn.objects.create(sale=self.sale, customer=self.sale.customer, bill_no='V1', notes='VOID | x')
        SaleRetrnItem.objects.bulk_create([SaleRetrnItem(sale_return=ret, product=self.product, qty=Decimal('4'),
                                                         price=Decimal('200'), total_amt=Decimal('800'))])
        self.assertEqual(vendor_earnings(self.profile.vendor)['balance'], 0)

    def test_statement_pdf_and_web_pages_show_it(self):
        from django.urls import reverse
        self.give_back(self.sale, '1')
        st = vs.build_statement(self.profile, *self.month())
        self.assertTrue(vs.render_pdf(st).startswith(b'%PDF'))
        self.client.force_login(self.profile.user)
        for name in ('vendor_dashboard', 'vendor_profit', 'vendor_profit_export'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
