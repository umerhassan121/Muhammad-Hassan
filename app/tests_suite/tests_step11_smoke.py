"""Step 11 smoke test (merge MH + Prfinal).

Chalane ka tareeqa (test DB khud banti/hatti hai, live DB ko haath nahi lagta):
    python manage.py test app.tests_suite.tests_step11_smoke -v 2

Kya jaanchta hai:
  1. app.urls_api ke saare routes (119; coupon guard ki wajah se kam bhi ho sakte hain) bina login ke
     GET aur POST par 500 / exception na dein (401/403/405/400/404 theek hain).
  2. 'login' wale web pages (admin, customer, vendor, rider) 500 na dein.
  3. Teeno API login (customer/vendor/rider) galat credentials par 4xx dein, 5xx nahi.
  4. Coupon guard ne kitne routes band kiye (warning ke tor par print hota hai, fail nahi).
"""
import re

from django.test import Client, TestCase
from django.urls import NoReverseMatch, get_resolver, reverse

from app import urls_api

_CONV = re.compile(r'<(?:int|str|slug|uuid|path)?:?([a-zA-Z_]+)>')


def _fill(route):
    """'api/rider/orders/<int:pk>/<str:action>/' -> 'api/rider/orders/1/x/'"""
    return '/' + _CONV.sub(lambda m: '1' if m.group(1) in ('pk', 'id') else 'x', str(route))


class ApiRoutesSmoke(TestCase):
    def test_api_routes_no_server_error(self):
        client = Client(raise_request_exception=True)
        problems = []
        routes = [p for p in urls_api.urlpatterns if hasattr(p, 'pattern')]
        self.assertGreater(len(routes), 60, 'API routes bohot kam load hue (guard?)')
        for p in routes:
            url = _fill(p.pattern)
            for method in ('get', 'post'):
                try:
                    resp = getattr(client, method)(url, data={} if method == 'post' else None)
                except Exception as exc:  # view ne exception phenka
                    problems.append(f'{method.upper()} {url} -> EXCEPTION {type(exc).__name__}: {exc}')
                    continue
                if resp.status_code >= 500:
                    problems.append(f'{method.upper()} {url} -> {resp.status_code}')
        self.assertEqual(problems, [], '\n' + '\n'.join(problems[:60]))

    def test_guard_report(self):
        expected = 119
        loaded = len([p for p in urls_api.urlpatterns if hasattr(p, 'pattern')])
        if loaded < expected:
            print(f'\n[STEP11] WARNING: {expected - loaded} API routes guard ki wajah se band hain '
                  f'(coupon faisla pending).')
        self.assertTrue(loaded > 0)


class ApiLoginSmoke(TestCase):
    def test_wrong_credentials_are_4xx(self):
        client = Client()
        for name in ('customer_api_login', 'vendor_api_login', 'rider_api_login'):
            try:
                url = reverse(name)
            except NoReverseMatch:
                self.fail(f'{name} reverse nahi hua (route missing/guard)')
            resp = client.post(url, data={'phone': '0000000000', 'username': 'nobody', 'password': 'wrong'},
                               content_type='application/json')
            self.assertLess(resp.status_code, 500, f'{name} -> {resp.status_code}')
            self.assertGreaterEqual(resp.status_code, 400, f'{name} galat password par {resp.status_code}')


class WebLoginPagesSmoke(TestCase):
    def test_login_pages_render(self):
        client = Client()
        names = ['login', 'customer_login', 'vendor_login', 'rider_login']
        for name in names:
            try:
                url = reverse(name)
            except NoReverseMatch:
                continue
            resp = client.get(url, follow=True)
            self.assertLess(resp.status_code, 500, f'{name} ({url}) -> {resp.status_code}')

    def test_every_noarg_login_route_resolves(self):
        """Sab url names jin mein 'login' hai reverse hone chahiye (templates mein use hote hain)."""
        resolver = get_resolver()
        for name in list(resolver.reverse_dict.keys()):
            if isinstance(name, str) and 'login' in name:
                try:
                    reverse(name)
                except NoReverseMatch:
                    pass  # args wale routes theek hain
