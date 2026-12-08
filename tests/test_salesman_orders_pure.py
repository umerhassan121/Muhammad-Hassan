"""Salesman order ke pure tests: rate tiers aur qty ki hadd.

Run:  python tests/test_salesman_orders_pure.py
"""
import importlib.util
import os
import sys
import types
import unittest
from decimal import Decimal as D
from types import SimpleNamespace as NS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name):
    spec = importlib.util.spec_from_file_location(
        'sm_pure.' + name, os.path.join(ROOT, 'app', 'utils', name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


sys.modules['sm_pure'] = types.ModuleType('sm_pure')
sys.modules['sm_pure'].__path__ = []
pricing = _load('wholesale_pricing')
cart = _load('wholesale_cart')


class TierTests(unittest.TestCase):
    TIERS = [NS(customer_group_id=None, min_qty=q, price=D(p), is_active=True)
             for q, p in ((1, '100'), (10, '90'), (50, '85'))]

    def test_tiers(self):
        for qty, price in ((1, '100'), (9, '100'), (10, '90'), (49, '90'), (50, '85')):
            self.assertEqual(pricing.get_wholesale_price(None, None, qty, tiers=self.TIERS), D(price), qty)

    def test_qty_limits(self):
        for bad in (0, -1, 'abc', None, 'nan', 'inf', 1000001):
            self.assertIsNone(cart.parse_qty(bad), bad)
        self.assertEqual(cart.parse_qty('2.5'), 2.5)


if __name__ == '__main__':
    unittest.main()
