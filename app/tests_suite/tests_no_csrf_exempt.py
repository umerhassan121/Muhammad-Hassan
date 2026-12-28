"""
Guard: app ke kisi view par csrf_exempt wapas na aa jaye.

Run:  python manage.py test app.tests_suite.tests_no_csrf_exempt
"""
import pathlib
import re

from django.test import SimpleTestCase

import app.views as old_views

TOKEN_APIS = {
    'customer/push_actions.py': 1,
    'customer/views_customer_api.py': 6,
    'customer/views_guest_order.py': 4,
    'customer/views_rider_api.py': 2,
    'customer/views_vendor_api/auth.py': 1,
    'customer/views_vendor_api/core.py': 1,
    'customer/views_vendor_pos.py': 1,
}

APP_DIR = pathlib.Path(__file__).resolve().parent.parent


class NoCsrfExemptTests(SimpleTestCase):
    def test_dead_pos_views_are_gone(self):
        for name in ('pos_quick_add', 'pos_complete_sale', 'pos_hold_sale'):
            self.assertFalse(hasattr(old_views, name), name)

    def test_no_csrf_exempt_in_app_code(self):
        offenders = []
        for path in APP_DIR.rglob('*.py'):
            rel = path.relative_to(APP_DIR).as_posix()
            if rel.startswith(('migrations/', '_backups/')) or path.name.startswith('tests_'):
                continue
            text = path.read_text(encoding='utf-8', errors='ignore')
            count = len(re.findall(r'^\s*@csrf_exempt\b', text, re.M))
            if count or re.search(r'csrf_exempt\s*\(', text):
                offenders.append((rel, count))
        # sirf token / signed-token / bina-login JSON APIs (cookie login par bharosa nahi). Ginti bhi fix hai.
        self.assertEqual(sorted(offenders), sorted(TOKEN_APIS.items()), 'naya csrf_exempt: %s' % offenders)
