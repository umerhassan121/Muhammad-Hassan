"""Wholesale Step 9: security ki static jaanch (Django nahi chahiye, source code parhta hai).

  * har wholesale portal view par wholesale_required (login + wholesale customer)
  * har staff view par login_required + perm_required
  * paisa / stock / status badalne wale views sirf POST (CSRF se mehfooz)
  * koi csrf_exempt nahi
  * har <form method="post"> mein {% csrf_token %}
  * urls.py mein har naya wholesale path maujood

Run from the project root:  python -I tests/test_wholesale_security_static.py
"""
import ast
import os
import re
import unittest


def _urls_text():
    """app/urls/ package ki sab files ek text mein (pehle app/urls.py thi)."""
    import glob as _glob
    import os as _os
    root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    return '\n'.join(open(p, encoding='utf-8').read()
                     for p in sorted(_glob.glob(_os.path.join(root, 'app', 'urls', '*.py'))))


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
        return f.read()


def _decorators(rel):
    """{function name: [decorator names]} (sirf module-level functions)."""
    out = {}
    for node in ast.parse(_read(rel)).body:
        if isinstance(node, ast.FunctionDef):
            names = []
            for d in node.decorator_list:
                target = d.func if isinstance(d, ast.Call) else d
                names.append(target.id if isinstance(target, ast.Name) else getattr(target, 'attr', ''))
            out[node.name] = names
    return out


SALES = 'app/views_frontend/pos_sales/sales.py'
OVERDUE = 'app/views_frontend/pos_sales/overdue.py'
PORTAL = 'app/customer/views_wholesale.py'

STAFF_POST_ONLY = {SALES: ['sale_order_approve', 'sale_order_reject', 'sale_order_quick_status',
                           'challan_dispatch', 'challan_receive', 'challan_convert_to_sale',
                           'sale_order_convert_invoice']}
STAFF_LOGIN_PERM = {SALES: ['wholesale_price_lookup', 'sale_order_create', 'sale_order_approve',
                            'sale_order_reject', 'sale_order_quick_status', 'sale_order_create_challan',
                            'challan_dispatch', 'challan_receive', 'challan_print',
                            'challan_convert_to_sale', 'sale_order_convert_invoice'],
                    OVERDUE: ['overdue_invoices_report', 'customer_statement_print']}
PORTAL_POST_ONLY = ['cart_add', 'cart_update', 'cart_remove', 'place_order']
PORTAL_PUBLIC_HELPERS = {'wholesale_required'}      # decorator khud, view nahi

TEMPLATES = [
    'templates/orders/sale_order_detail.html', 'templates/orders/sale_order_list.html',
    'templates/orders/challan_detail.html', 'templates/orders/challan_list.html',
    'templates/orders/sale_order_create.html', 'templates/orders/overdue_report.html',
    'templates/orders/customer_statement_print.html',
    'templates/customer_portal/wholesale/cart.html', 'templates/customer_portal/wholesale/catalog.html',
    'templates/customer_portal/wholesale/khata.html',
]


class StaffViews(unittest.TestCase):
    def test_login_and_permission_on_every_staff_view(self):
        for rel, funcs in STAFF_LOGIN_PERM.items():
            decs = _decorators(rel)
            for fn in funcs:
                self.assertIn(fn, decs, f'{fn} {rel} mein nahi mila')
                self.assertIn('login_required', decs[fn], f'{fn}: login_required nahi')
                self.assertIn('perm_required', decs[fn], f'{fn}: perm_required nahi')

    def test_state_changing_views_are_post_only(self):
        for rel, funcs in STAFF_POST_ONLY.items():
            decs = _decorators(rel)
            for fn in funcs:
                self.assertIn('require_POST', decs[fn], f'{fn}: sirf POST hona chahiye (CSRF)')

    def test_create_challan_checks_method_in_body(self):
        src = _read(SALES)
        body = src.split('def sale_order_create_challan', 1)[1].split('\n@login_required', 1)[0]
        self.assertIn("request.method != 'POST'", body)


class PortalViews(unittest.TestCase):
    def test_every_portal_view_has_wholesale_required(self):
        decs = _decorators(PORTAL)
        views = [n for n, d in decs.items()
                 if not n.startswith('_') and n not in PORTAL_PUBLIC_HELPERS]
        self.assertGreaterEqual(len(views), 11)
        for fn in views:
            self.assertIn('wholesale_required', decs[fn], f'{fn}: wholesale_required nahi')

    def test_portal_mutations_are_post_only(self):
        decs = _decorators(PORTAL)
        for fn in PORTAL_POST_ONLY:
            self.assertIn('require_POST', decs[fn], f'{fn}: sirf POST')

    def test_wholesale_required_checks_customer_type(self):
        src = _read(PORTAL)
        self.assertIn('customer.is_wholesale', src)
        self.assertIn('customer_login_required', src)

    def test_customer_data_always_from_logged_in_customer(self):
        """Khata / orders: customer URL ya GET se nahi, hamesha request.wh_customer se."""
        src = _read(PORTAL)
        for fn in ('my_khata', 'my_statement', 'my_orders'):
            body = src.split(f'def {fn}', 1)[1].split('\n@wholesale_required', 1)[0]
            self.assertIn('request.wh_customer', body, fn)
            self.assertNotIn("request.GET.get('customer", body, fn)
            self.assertNotIn('request.POST.get(\'customer', body, fn)
        own = src.split('def _own_order', 1)[1].split('\n@wholesale_required', 1)[0]
        self.assertIn('customer=request.wh_customer', own)


class Csrf(unittest.TestCase):
    def test_no_csrf_exempt_in_wholesale_code(self):
        for rel in (PORTAL, SALES, OVERDUE, 'app/utils/order_approval.py', 'app/utils/order_invoicing.py'):
            self.assertNotIn('csrf_exempt', _read(rel), rel)

    def test_every_post_form_has_csrf_token(self):
        for rel in TEMPLATES:
            if not os.path.exists(os.path.join(ROOT, rel)):
                continue
            html = _read(rel)
            for m in re.finditer(r'<form\b[^>]*method=["\']post["\'][^>]*>(.*?)</form>', html, re.I | re.S):
                self.assertIn('csrf_token', m.group(0), f'{rel}: POST form mein csrf_token nahi')

    def test_no_state_change_links_left(self):
        """Ab koi <a href> in POST-only views ki taraf nahi."""
        pat = re.compile(r"<a\b[^>]*href=\"\{% url '(sale_order_quick_status|sale_order_convert_invoice|"
                         r"challan_convert_to_sale|challan_dispatch|challan_receive)'", re.I)
        for rel in TEMPLATES:
            if os.path.exists(os.path.join(ROOT, rel)):
                self.assertIsNone(pat.search(_read(rel)), f'{rel}: GET link bacha hai')


class Urls(unittest.TestCase):
    def test_all_wholesale_routes_present(self):
        urls = _urls_text()
        for name in ('wh_catalog', 'wh_cart', 'wh_cart_add', 'wh_cart_update', 'wh_cart_remove', 'wh_place_order',
                     'wh_order_sent', 'wh_my_orders', 'wh_order_detail', 'wh_khata', 'wh_statement',
                     'overdue_invoices_report', 'customer_statement_print', 'sale_order_approve',
                     'sale_order_reject', 'wholesale_price_lookup', 'challan_print', 'challan_dispatch',
                     'challan_receive'):
            self.assertIn(f"name='{name}'", urls, name)

    def test_no_duplicate_route_names_added_by_wholesale(self):
        urls = _urls_text()
        for name in ('wh_khata', 'wh_statement', 'overdue_invoices_report', 'customer_statement_print'):
            self.assertEqual(urls.count(f"name='{name}'"), 1, name)


if __name__ == '__main__':
    unittest.main()
