"""Salesman item 8: GPS check-in ka hisaab (Django nahi chahiye).

Run from the project root:  python -I tests/test_salesman_checkin_pure.py
"""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('cr', os.path.join(ROOT, 'app/utils/checkin_rules.py'))
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)

SHOP = (30.297800, 71.935100)


def north(metres):
    """Dukan se itne meter shimal (1 degree latitude ~ 111195 m)."""
    return SHOP[0] + metres / 111195.0, SHOP[1]


class Haversine(unittest.TestCase):
    def test_same_point_is_zero(self):
        self.assertAlmostEqual(cr.haversine_m(*SHOP, *SHOP), 0, places=3)

    def test_known_distance(self):
        for m in (50, 200, 1000):
            self.assertAlmostEqual(cr.haversine_m(*SHOP, *north(m)), m, delta=1.0)


class ValidPoint(unittest.TestCase):
    def test_good_and_bad(self):
        self.assertEqual(cr.valid_point('30.2', '71.9'), (30.2, 71.9))
        for bad in ((None, None), ('x', '1'), (91, 10), (10, 181), (0, 0), (float('nan'), 1), ('', '')):
            self.assertIsNone(cr.valid_point(*bad), bad)


class Classify(unittest.TestCase):
    def test_near_is_verified(self):
        self.assertEqual(cr.classify(120, 20), 'verified')
        self.assertEqual(cr.classify(200, 20), 'verified')       # hadd par bhi theek

    def test_far_is_flagged(self):
        self.assertEqual(cr.classify(201, 20), 'far')
        self.assertEqual(cr.classify(5000, None), 'far')

    def test_weak_gps_is_not_a_verdict(self):
        self.assertEqual(cr.classify(5000, 400), 'weak_gps')
        self.assertEqual(cr.classify(50, 400), 'weak_gps')

    def test_no_shop_location(self):
        self.assertEqual(cr.classify(None, 10), 'no_shop_location')

    def test_custom_radius(self):
        self.assertEqual(cr.classify(300, 10, radius_m=500), 'verified')


if __name__ == '__main__':
    unittest.main()
