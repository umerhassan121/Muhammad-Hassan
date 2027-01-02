from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase

from app.utils import business_tools, income_assistant as ia


class BusinessToolsTests(TestCase):
    def test_declared_tools_exist(self):
        names = [d['name'] for d in ia.tool_declarations()[0]['functionDeclarations']]
        for name in business_tools.TOOLS:
            self.assertIn(name, names)

    def test_owner_can_read_and_stranger_cannot(self):
        boss = User.objects.create_superuser('boss', 'b@x.com', 'x-Pass-12345')
        other = User.objects.create_user('other', 'o@x.com', 'x-Pass-12345')
        for name in business_tools.TOOLS:
            self.assertIsInstance(business_tools.run(name, {}, date.today(), boss), dict)
            with self.assertRaises(ValueError):
                business_tools.run(name, {}, date.today(), other)


from app.tests_suite.tests_sale_flow import SaleFlowBase


class BusinessToolFigureTests(SaleFlowBase):
    def test_sale_and_dues_figures(self):
        sale = self.make_sale(qty=8, price=150, discount=100)
        got = business_tools.sales_summary({'period': 'today'}, date.today())
        self.assertEqual((got['bills'], got['sale_after_discount']), (1, 1100.0))
        sale.refresh_from_db()
        dues = business_tools.customer_dues({}, date.today())
        self.assertEqual(dues['total_due'], float(sale.total_amount() - sale.paid))
        self.assertIsInstance(business_tools.low_stock({}, date.today())['items'], list)
