"""Django test - Step 4: batches without selling price (income_sales_link.no_selling_price_batches),
the "Stock: Lagat vs Sale" tile warning and the purchase-page flag.

Copy to app/tests_income_stock_unpriced.py aur chalao:  python manage.py test app.tests_income_stock_unpriced
NOTE: Django install ke baghair likha gaya - agar IncomeSource ke field naam alag hon to setUp theek karo
(assertions asal cheez hain).
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from app.models import IncomeSource, Product, StockBatch, Warehouse
from app.utils import income_sales_link


class UnpricedBatchTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'b@x.com', 'x')
        self.client.force_login(self.admin)
        self.wh = Warehouse.objects.create(name='Main')
        self.wh2 = Warehouse.objects.create(name='Other')
        self.p = Product.objects.create(name='Urea')
        self.b1 = StockBatch.add_batch(self.p, 6, 100, warehouse=self.wh)    # no selling price
        self.b2 = StockBatch.add_batch(self.p, 4, 110, warehouse=self.wh)
        StockBatch.objects.filter(pk=self.b2.pk).update(selling_price=Decimal('150'))
        self.b3 = StockBatch.add_batch(self.p, 3, 90, warehouse=self.wh2)    # other warehouse, no price

    def test_counts_only_shelf_batches_without_price(self):
        self.assertEqual(income_sales_link.no_selling_price_batches(), 2)
        self.assertEqual(income_sales_link.no_selling_price_batches(self.wh.id), 1)
        self.assertEqual(income_sales_link.no_selling_price_batches(self.wh2.id), 1)

    def test_sold_out_batch_is_not_counted(self):
        StockBatch.objects.filter(pk=self.b1.pk).update(remaining_qty=0)
        self.assertEqual(income_sales_link.no_selling_price_batches(self.wh.id), 0)

    def test_setting_price_removes_it_and_changes_gap(self):
        before = (income_sales_link.unsold_stock_sale_value(self.wh.id)
                  - income_sales_link.unsold_stock_value(self.wh.id))
        StockBatch.objects.filter(pk=self.b1.pk).update(selling_price=Decimal('130'))
        self.assertEqual(income_sales_link.no_selling_price_batches(self.wh.id), 0)
        after = (income_sales_link.unsold_stock_sale_value(self.wh.id)
                 - income_sales_link.unsold_stock_value(self.wh.id))
        self.assertEqual(after - before, Decimal('180'))          # 6 x (130 - 100)

    def test_unknown_category_list_counts_nothing(self):
        self.assertEqual(income_sales_link.no_selling_price_batches(None, []), 0)

    def test_tile_shows_warning_then_hides_it(self):
        src = IncomeSource.objects.create(name='Shop', link_type='sales', link_warehouse=self.wh,
                                          expense_basis='purchase')
        url = reverse('income_source_detail', args=[src.pk])
        self.assertContains(self.client.get(url), 'batch ka selling price set nahi')
        StockBatch.objects.filter(pk=self.b1.pk).update(selling_price=Decimal('130'))
        self.assertNotContains(self.client.get(url), 'batch ka selling price set nahi')

    def test_purchase_search_flags_product_without_price(self):
        url = reverse('search_products_purchase')
        r = self.client.get(url, {'q': 'Urea', 'warehouse_id': self.wh.id})
        self.assertFalse(r.json()['products'][0]['no_selling_price'])     # b2 already has a price
        StockBatch.objects.filter(product=self.p).update(selling_price=Decimal('0'))
        r = self.client.get(url, {'q': 'Urea', 'warehouse_id': self.wh.id})
        self.assertTrue(r.json()['products'][0]['no_selling_price'])
        StockBatch.objects.filter(product=self.p).update(selling_price=Decimal('200'))
        r = self.client.get(url, {'q': 'Urea', 'warehouse_id': self.wh.id})
        self.assertFalse(r.json()['products'][0]['no_selling_price'])
