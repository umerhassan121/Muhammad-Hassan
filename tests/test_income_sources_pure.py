"""Income Sources tests that need no Django.

Run from the project root:  python -I tests/test_income_sources_pure.py
"""
import importlib.util
import os
import unittest
from decimal import Decimal as D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('income_tree', os.path.join(ROOT, 'app/utils/income_tree.py'))
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)

# 1 Farm -> 2 Eggs, 3 Meat -> 4 Broiler ; 5 Shop (separate parent)
PAIRS = [(1, None), (2, 1), (3, 1), (4, 3), (5, None)]
CM = t.build_children_map(PAIRS)
PARENT = {i: p for i, p in PAIRS}


class TreeTests(unittest.TestCase):
    def test_descendants(self):
        self.assertEqual(sorted(t.descendant_ids(CM, 1)), [1, 2, 3, 4])
        self.assertEqual(sorted(t.descendant_ids(CM, 1, include_self=False)), [2, 3, 4])
        self.assertEqual(t.descendant_ids(CM, 4), [4])

    def test_cycle_detection(self):
        self.assertTrue(t.would_create_cycle(PARENT, 1, 1))        # own parent
        self.assertTrue(t.would_create_cycle(PARENT, 1, 4))        # under own grandchild
        self.assertFalse(t.would_create_cycle(PARENT, 4, 2))       # sideways move is fine
        self.assertFalse(t.would_create_cycle(PARENT, 4, None))    # make top level

    def test_rollup_counts_each_entry_once(self):
        own = {1: (D('100'), D('10')), 2: (D('50'), D('5')), 4: (D('30'), D('3')), 5: (D('7'), D('0'))}
        r = t.rollup(CM, own)
        self.assertEqual(r[1], (D('180'), D('18')))     # 100+50+30 (3 has no own entry)
        self.assertEqual(r[3], (D('30'), D('3')))
        self.assertEqual(r[2], (D('50'), D('5')))
        self.assertEqual(r[5], (D('7'), D('0')))
        # sum of top-level parents == grand total
        grand = (sum(i for i, _ in own.values()), sum(e for _, e in own.values()))
        top = (r[1][0] + r[5][0], r[1][1] + r[5][1])
        self.assertEqual(grand, top)

    def test_rollup_empty(self):
        r = t.rollup(CM, {})
        self.assertEqual(r[1], (D('0'), D('0')))

    def test_profit_can_be_negative(self):
        self.assertEqual(t.profit(D('10'), D('25.5')), D('-15.5'))
        self.assertEqual(t.profit(None, None), D('0'))

    def test_flatten_order_and_depth(self):
        names = {1: 'Farm', 2: 'Eggs', 3: 'Meat', 4: 'Broiler', 5: 'Aaa Shop'}
        self.assertEqual(t.flatten_tree(CM, names), [(5, 0), (1, 0), (2, 1), (3, 1), (4, 2)])

    def test_cycle_in_data_does_not_hang(self):
        bad = t.build_children_map([(1, 2), (2, 1)])
        self.assertEqual(sorted(t.descendant_ids(bad, 1)), [1, 2])


class SalesLinkConflictTests(unittest.TestCase):
    c = staticmethod(lambda linked, cand: t.sales_link_conflict(linked, cand))

    def test_first_link_ok(self):
        self.assertIsNone(self.c([], (1, None)))
        self.assertIsNone(self.c([], (1, 7)))

    def test_editing_itself_is_ok(self):
        self.assertIsNone(self.c([(1, None)], (1, None)))

    def test_all_sales_excludes_others(self):
        self.assertIsNotNone(self.c([(1, 7)], (2, None)))
        self.assertIsNotNone(self.c([(1, None)], (2, 7)))
        self.assertIsNotNone(self.c([(1, None)], (2, None)))

    def test_distinct_warehouses_ok_same_not(self):
        self.assertIsNone(self.c([(1, 7)], (2, 8)))
        self.assertIsNotNone(self.c([(1, 7)], (2, 7)))



class ReturnCostTests(unittest.TestCase):
    def test_unit_cost_from_sale(self):
        self.assertEqual(t.return_unit_cost(D('280.00'), 28.0, D('15')), D('10.00'))

    def test_old_sale_falls_back_to_price(self):
        self.assertEqual(t.return_unit_cost(None, None, D('15')), D('15'))
        self.assertEqual(t.return_unit_cost(D('0'), 0, D('15')), D('15'))


if __name__ == '__main__':
    unittest.main()
