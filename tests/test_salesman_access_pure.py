"""Salesman permissions ke pure tests (Django ke bina).

Run:  python tests/test_salesman_access_pure.py
"""
import importlib.util
import os
import unittest

_PATH = os.path.join(os.path.dirname(__file__), '..', 'app', 'security', 'permission_catalog.py')
_spec = importlib.util.spec_from_file_location('permission_catalog', _PATH)
cat = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cat)


class SalesmanPermissionTests(unittest.TestCase):
    def full(self, role):
        return set(cat.ROLE_DEFAULTS[role][0])

    def test_keys_exist_once(self):
        for key in ('take_salesman_orders', 'manage_salesman_routes'):
            self.assertEqual(cat.ALL_KEYS.count(key), 1)

    def test_salesman_defaults(self):
        self.assertIn('take_salesman_orders', self.full('salesman'))
        self.assertNotIn('manage_salesman_routes', self.full('salesman'))

    def test_route_management_only_owner(self):
        self.assertIn('manage_salesman_routes', self.full('owner'))
        for role in ('manager', 'salesman', 'accountant', 'warehouse'):
            self.assertNotIn('manage_salesman_routes', self.full(role), role)


if __name__ == '__main__':
    unittest.main()
