"""Wholesale rate tiers ke tests jo Django nahi chahte.

Run from the project root:  python -I tests/test_wholesale_pricing_pure.py
"""
import importlib.util
import os
import unittest
from decimal import Decimal as D
from types import SimpleNamespace as NS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    'wholesale_pricing', os.path.join(ROOT, 'app/utils/wholesale_pricing.py'))
wp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wp)

get = wp.get_wholesale_price


def tier(min_qty, price, group=None, active=True):
    return NS(customer_group_id=group, min_qty=min_qty, price=D(str(price)), is_active=active)


ALL = [tier(1, 100), tier(10, 90), tier(50, 85)]
GROUP_7 = [tier(1, 95, 7), tier(10, 80, 7)]


class ThreeTiers(unittest.TestCase):
    def test_tiers(self):
        c = NS(group_id=None)
        for qty, want in ((1, '100'), (5, '100'), (10, '90'), (49.5, '90'), (50, '85'), (60, '85')):
            self.assertEqual(get(None, c, qty, tiers=ALL), D(want), msg=qty)


class Groups(unittest.TestCase):
    def test_group_tiers_win(self):
        c = NS(group_id=7)
        self.assertEqual(get(None, c, 5, tiers=ALL + GROUP_7), D('95'))
        self.assertEqual(get(None, c, 10, tiers=ALL + GROUP_7), D('80'))

    def test_group_without_match_falls_back_to_all(self):
        c = NS(group_id=7)
        t = ALL + [tier(10, 80, 7)]
        self.assertEqual(get(None, c, 5, tiers=t), D('100'))
        self.assertEqual(get(None, c, 60, tiers=t), D('80'))

    def test_other_group_and_no_group_ignore_group_tiers(self):
        self.assertEqual(get(None, NS(group_id=3), 20, tiers=ALL + GROUP_7), D('90'))
        self.assertEqual(get(None, NS(group_id=None), 20, tiers=ALL + GROUP_7), D('90'))


class Edges(unittest.TestCase):
    def test_none_cases(self):
        c = NS(group_id=None)
        self.assertIsNone(get(None, c, 5, tiers=[tier(10, 90)]))
        self.assertIsNone(get(None, c, 5, tiers=[]))

    def test_inactive_skipped(self):
        c = NS(group_id=None)
        self.assertEqual(get(None, c, 20, tiers=[tier(1, 100), tier(10, 90, active=False)]), D('100'))


class EffectiveTiers(unittest.TestCase):
    def test_no_group_shows_all_group_tiers(self):
        out = wp.effective_tiers(ALL + GROUP_7, None)
        self.assertEqual([(t['min_qty'], t['price']) for t in out],
                         [(1, D('100')), (10, D('90')), (50, D('85'))])

    def test_group_overrides_where_it_has_tiers(self):
        out = wp.effective_tiers(ALL + GROUP_7, 7)
        self.assertEqual([(t['min_qty'], t['price']) for t in out],
                         [(1, D('95')), (10, D('80'))])     # group ke tier match hon to wohi lagte hain

    def test_same_price_tiers_collapsed_and_inactive_skipped(self):
        t = [tier(1, 100), tier(5, 100), tier(10, 90, active=False), tier(20, 80)]
        out = wp.effective_tiers(t, None)
        self.assertEqual([(x['min_qty'], x['price']) for x in out], [(1, D('100')), (20, D('80'))])

    def test_empty(self):
        self.assertEqual(wp.effective_tiers([], None), [])


if __name__ == '__main__':
    unittest.main()
