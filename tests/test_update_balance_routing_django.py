"""Django test - child cash plan Step 2: CashBalance.update_balance ki routing.

Copy to app/tests_update_balance_routing.py aur chalao:  python manage.py test app.tests_update_balance_routing
NOTE: Django install ke baghair likha gaya - agar IncomeSource ke field naam alag hon to setUp theek karo
(assertions asal cheez hain).
"""
from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.test import TestCase

from app.models import CashBalance, CashTransaction, IncomeSource, SourceCash, SourceCashTransaction


class UpdateBalanceRoutingTest(TestCase):
    def setUp(self):
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Parent')
        self.kid = IncomeSource.objects.create(name='Child', parent=self.root)

    def main(self):
        return CashBalance.objects.get(id=1).balance

    def pocket(self):
        r = SourceCash.objects.filter(source=self.kid).first()
        return r.balance if r else D('0')

    def test_child_sale_goes_to_pocket_not_main(self):
        n = CashTransaction.objects.count()
        CashBalance.update_balance(D('15000'), 'sale', shares={self.kid.id: D('15000')}, origin='sales')
        self.assertEqual(self.main(), D('100000'))
        self.assertEqual(self.pocket(), D('15000'))
        self.assertEqual(CashTransaction.objects.count(), n)            # main_part 0 -> row nahi

    def test_half_child_half_root(self):
        CashBalance.update_balance(D('10000'), 'sale', shares={self.kid.id: D('5000'), self.root.id: D('5000')},
                                   origin='sales')
        self.assertEqual(self.main(), D('105000'))
        self.assertEqual(self.pocket(), D('5000'))

    def test_pocket_short_rolls_back_main(self):
        with self.assertRaises(ValidationError):
            CashBalance.update_balance(D('500'), 'withdraw', shares={self.kid.id: D('300'), self.root.id: D('200')},
                                       origin='purchase')
        self.assertEqual(self.main(), D('100000'))                      # main bhi wapas
        self.assertEqual(SourceCashTransaction.objects.count(), 0)

    def test_child_refund_from_pocket(self):
        CashBalance.update_balance(D('15000'), 'sale', shares={self.kid.id: D('15000')}, origin='sales')
        CashBalance.update_balance(D('3000'), 'withdraw', shares={self.kid.id: D('3000')}, origin='sale_refund')
        self.assertEqual(self.pocket(), D('12000'))
        self.assertEqual(self.main(), D('100000'))

    def test_no_shares_unchanged(self):
        CashBalance.update_balance(D('1000'), 'withdraw')
        self.assertEqual(self.main(), D('99000'))


class SaleCashTest(TestCase):
    """Step 3: post_sale_cash - child ki sale pocket mein, refund pocket se."""
    def setUp(self):
        from django.contrib.auth.models import User
        from app.models import Category, Customer, Product, Sale, SaleItem, Warehouse
        from app.models import IncomeSourceCategory
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Parent')
        self.kid = IncomeSource.objects.create(name='Child', parent=self.root)
        self.user = User.objects.create_user('u', password='x')
        self.wh = Warehouse.objects.create(name='Main')
        cat = Category.objects.create(name='KidCat')
        IncomeSourceCategory.objects.create(source=self.kid, category=cat)
        prod = Product.objects.create(name='Item', category=cat)
        cust = Customer.objects.create(name='C')
        self.sale = Sale.objects.create(customer=cust, warehouse=self.wh)
        SaleItem.objects.create(sale=self.sale, product=prod, qty=1, price=D('15000'))

    def pocket(self):
        r = SourceCash.objects.filter(source=self.kid).first()
        return r.balance if r else D('0')

    def test_sale_refund_and_credit(self):
        from app.utils.sale_cash import post_sale_cash
        post_sale_cash(self.sale, D('15000'), self.user, 'sale')
        self.assertEqual(self.pocket(), D('15000'))
        self.assertEqual(CashBalance.objects.get(id=1).balance, D('100000'))
        post_sale_cash(self.sale, D('0'), self.user, 'udhaar')           # udhaar: kuch nahi
        self.assertEqual(self.pocket(), D('15000'))
        post_sale_cash(self.sale, D('3000'), self.user, 'refund', refund=True)
        self.assertEqual(self.pocket(), D('12000'))
        with self.assertRaises(ValidationError):                          # pocket se zyada refund
            post_sale_cash(self.sale, D('20000'), self.user, 'refund', refund=True)
        self.assertEqual(self.pocket(), D('12000'))
        self.assertEqual(CashBalance.objects.get(id=1).balance, D('100000'))


class PurchaseCashTest(TestCase):
    """Step 4: purchase_shares - child apne paise se pocket se, 'Parent ke paise se' main se."""
    def setUp(self):
        from django.contrib.auth.models import User
        from app.models import (Category, IncomeSourceCategory, Product, Purchase, PurchaseItem, Vendor,
                                Warehouse, ParentDue)
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Parent')
        self.kid = IncomeSource.objects.create(name='Child', parent=self.root)
        self.user = User.objects.create_user('u', password='x')
        wh = Warehouse.objects.create(name='Main')
        cat = Category.objects.create(name='KidCat')
        IncomeSourceCategory.objects.create(source=self.kid, category=cat)
        prod = Product.objects.create(name='Item', category=cat)
        vendor = Vendor.objects.create(name='V')
        self.purchase = Purchase.objects.create(vendor=vendor, warehouse=wh)
        self.i1 = PurchaseItem.objects.create(purchase=self.purchase, product=prod, qty=1, price=D('5000'))
        self.i2 = PurchaseItem.objects.create(purchase=self.purchase, product=prod, qty=1, price=D('5000'))
        self.ParentDue = ParentDue
        SourceCash.objects.create(source=self.kid, balance=D('20000'))

    def pocket(self):
        return SourceCash.objects.get(source=self.kid).balance

    def main(self):
        return CashBalance.objects.get(id=1).balance

    def test_own_money_from_pocket(self):
        from app.utils.cash_source import purchase_shares
        CashBalance.update_balance(D('10000'), 'purchase', shares=purchase_shares(self.purchase, D('10000')),
                                   origin='purchase', related_obj=self.purchase)
        self.assertEqual(self.pocket(), D('10000'))
        self.assertEqual(self.main(), D('100000'))

    def test_parent_ticked_from_main_and_mixed(self):
        from app.utils.cash_source import purchase_shares
        self.ParentDue.objects.create(source=self.kid, kind='use', amount=D('5000'), purchase_item=self.i2)
        CashBalance.update_balance(D('10000'), 'purchase', shares=purchase_shares(self.purchase, D('10000')),
                                   origin='purchase', related_obj=self.purchase)
        self.assertEqual(self.pocket(), D('15000'))          # aadha pocket
        self.assertEqual(self.main(), D('95000'))            # aadha main

    def test_pocket_short_saves_nothing(self):
        from app.utils.cash_source import purchase_shares
        SourceCash.objects.filter(source=self.kid).update(balance=D('1000'))
        with self.assertRaises(ValidationError):
            CashBalance.update_balance(D('10000'), 'purchase', shares=purchase_shares(self.purchase, D('10000')),
                                       origin='purchase')
        self.assertEqual(self.main(), D('100000'))


class IncomeEntryCashTest(TestCase):
    """Step 5: income_sources._entry_cash / _cash_move - child ki entry pocket mein, 'Parent ke paise se' main se."""
    def setUp(self):
        from django.contrib.auth.models import User
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Parent')
        self.kid = IncomeSource.objects.create(name='Child', parent=self.root)
        self.user = User.objects.create_user('u', password='x')

    def pocket(self):
        r = SourceCash.objects.filter(source=self.kid).first()
        return r.balance if r else D('0')

    def main(self):
        return CashBalance.objects.get(id=1).balance

    def test_child_entry_and_delete(self):
        from app.utils.source_cash import entry_moves
        from app.views_frontend.finance.income_sources import _entry_cash
        _entry_cash(entry_moves(D('2000'), D('500')), self.kid.id, self.user, 'e')
        self.assertEqual((self.pocket(), self.main()), (D('1500'), D('100000')))
        _entry_cash(entry_moves(D('2000'), D('500'), reverse=True), self.kid.id, self.user, 'del')
        self.assertEqual((self.pocket(), self.main()), (D('0'), D('100000')))

    def test_parent_paid_expense_from_main(self):
        from app.utils.source_cash import entry_moves
        from app.views_frontend.finance.income_sources import _entry_cash
        _entry_cash(entry_moves(D('2000'), D('500'), True), self.kid.id, self.user, 'e')
        self.assertEqual((self.pocket(), self.main()), (D('2000'), D('99500')))

    def test_root_entry_still_main(self):
        from app.utils.source_cash import entry_moves
        from app.views_frontend.finance.income_sources import _entry_cash
        _entry_cash(entry_moves(D('2000'), D('500')), self.root.id, self.user, 'e')
        self.assertEqual(self.main(), D('101500'))

    def test_saving_from_pocket(self):
        from app.views_frontend.finance.income_sources import _cash_move
        SourceCash.objects.create(source=self.kid, balance=D('3000'))
        _cash_move(D('1000'), False, self.user, 'saving jama', source_id=self.kid.id, origin='saving')
        self.assertEqual(self.pocket(), D('2000'))
        _cash_move(D('1000'), True, self.user, 'saving nikala', source_id=self.kid.id, origin='saving')
        self.assertEqual(self.pocket(), D('3000'))
        with self.assertRaises(ValidationError):
            _cash_move(D('9000'), False, self.user, 'x', source_id=self.kid.id, origin='saving')


class ParentTransferTest(TestCase):
    """Step 6: parent <-> child asli transfer (source_cash.child_pays_parent / parent_gives_child)."""
    def setUp(self):
        from django.contrib.auth.models import User
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Parent')
        self.kid = IncomeSource.objects.create(name='Child', parent=self.root)
        self.grand = IncomeSource.objects.create(name='Grand', parent=self.kid)
        self.user = User.objects.create_user('u', password='x')

    def pocket(self, src):
        r = SourceCash.objects.filter(source=src).first()
        return r.balance if r else D('0')

    def main(self):
        return CashBalance.objects.get(id=1).balance

    def test_child_pays_parent_main(self):
        from app.utils import source_cash
        SourceCash.objects.create(source=self.kid, balance=D('15000'))
        source_cash.child_pays_parent(self.kid, D('10000'), self.user, 'wapsi')
        self.assertEqual((self.pocket(self.kid), self.main()), (D('5000'), D('110000')))

    def test_short_pocket_changes_nothing(self):
        from app.utils import source_cash
        SourceCash.objects.create(source=self.kid, balance=D('3000'))
        with self.assertRaises(ValidationError):
            source_cash.child_pays_parent(self.kid, D('10000'), self.user, 'wapsi')
        self.assertEqual((self.pocket(self.kid), self.main()), (D('3000'), D('100000')))

    def test_parent_gives_child_and_reverse(self):
        from app.utils import source_cash
        source_cash.parent_gives_child(self.kid, D('2000'), self.user, 'cash diya')
        self.assertEqual((self.pocket(self.kid), self.main()), (D('2000'), D('98000')))
        source_cash.child_pays_parent(self.kid, D('2000'), self.user, 'ulta', pocket_origin='adjust', parent_origin='adjust')
        self.assertEqual((self.pocket(self.kid), self.main()), (D('0'), D('100000')))

    def test_grandchild_pays_into_parent_pocket(self):       # D3
        from app.utils import source_cash
        SourceCash.objects.create(source=self.grand, balance=D('1000'))
        source_cash.child_pays_parent(self.grand, D('400'), self.user, 'wapsi')
        self.assertEqual((self.pocket(self.grand), self.pocket(self.kid), self.main()), (D('600'), D('400'), D('100000')))


class Step7ScreensTest(TestCase):
    """Step 7: dashboard teen raqam, child ka Cash tab + ledger, cash_split sirf root + Common."""
    def setUp(self):
        from django.contrib.auth.models import User
        CashBalance.update_balance(D('100000'), 'deposit')
        self.root = IncomeSource.objects.create(name='Parent')
        self.kid = IncomeSource.objects.create(name='Child', parent=self.root)
        self.user = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.client.force_login(self.user)
        from app.utils import source_cash
        source_cash.post(self.kid.id, D('5000'), True, self.user, 'test', 'sales')

    def test_cash_split_ignores_children(self):
        from app.utils.income_cash_split import cash_split
        split = cash_split()
        self.assertNotIn(self.kid.id, [k for k, v in split['own'].items() if v])
        self.assertEqual(split['main'], D('100000'))

    def test_dashboard_and_detail_pages(self):
        from django.urls import reverse
        r = self.client.get(reverse('income_dashboard'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['pockets_total'], D('5000'))
        self.assertEqual(r.context['shop_cash'], D('105000'))
        r = self.client.get(reverse('income_source_detail', args=[self.kid.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['pocket']['balance'], D('5000'))
        self.assertEqual(len(r.context['pocket']['ledger']), 1)
        r = self.client.get(reverse('income_source_detail', args=[self.root.pk]))
        self.assertEqual(r.context['pocket']['kids_total'], D('5000'))
