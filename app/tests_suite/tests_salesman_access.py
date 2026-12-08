"""Salesman Route Step 2: access helpers aur salesman_required.

Run:  python manage.py test app.tests_suite.tests_salesman_access
"""
from datetime import date

from django.contrib.auth.models import AnonymousUser, Group, User
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.test import RequestFactory, TestCase

from app.models import Customer
from app.models.trade.routes import Route, RouteStop
from app.security.salesman_access import (
    get_my_shop_or_404, my_routes, my_shops, salesman_required, todays_routes)


@salesman_required
def _page(request):
    return HttpResponse('ok')


class SalesmanAccessTests(TestCase):
    def setUp(self):
        grp, _ = Group.objects.get_or_create(name='Salesman')
        self.a = User.objects.create_user('sm_a', password='x')
        self.b = User.objects.create_user('sm_b', password='x')
        self.a.groups.add(grp)
        self.b.groups.add(grp)
        self.boss = User.objects.create_superuser('boss', 'b@example.com', 'x')

        def shop(code, kind='wholesale'):
            return Customer.objects.create(name=code, customer_code=code, customer_type=kind)

        self.a1, self.a2, self.b1, self.free = shop('A1'), shop('A2'), shop('B1'), shop('F1')
        self.retail = shop('R1', 'retail')
        self.ra = Route.objects.create(name='A', salesman=self.a, days='mon')
        self.rb = Route.objects.create(name='B', salesman=self.b, days='tue')
        RouteStop(route=self.ra, customer=self.a2, sequence=1).save()
        RouteStop(route=self.ra, customer=self.a1, sequence=2).save()
        RouteStop(route=self.rb, customer=self.b1, sequence=1).save()

    def test_only_own_shops_in_sequence(self):
        self.assertEqual(list(my_routes(self.a)), [self.ra])
        self.assertEqual(list(my_shops(self.a)), [self.a2, self.a1])

    def test_other_or_unrouted_shop_404(self):
        for shop in (self.b1, self.free, self.retail):
            with self.assertRaises(Http404):
                get_my_shop_or_404(self.a, shop.pk)
        self.assertEqual(get_my_shop_or_404(self.a, self.a1.pk), self.a1)

    def test_inactive_route_hidden(self):
        Route.objects.filter(pk=self.ra.pk).update(is_active=False)
        self.assertEqual(list(my_shops(self.a)), [])

    def test_superuser_sees_all_wholesale(self):
        self.assertEqual(set(my_shops(self.boss)), {self.a1, self.a2, self.b1, self.free})

    def test_todays_routes(self):
        self.assertEqual(list(todays_routes(self.a, date(2026, 12, 7))), [self.ra])   # Monday
        self.assertEqual(list(todays_routes(self.a, date(2026, 12, 8))), [])

    def _get(self, user):
        request = RequestFactory().get('/salesman/')
        request.user = user
        return _page(request)

    def test_decorator(self):
        self.assertEqual(self._get(AnonymousUser()).status_code, 302)
        self.assertEqual(self._get(self.a).status_code, 200)
        self.assertEqual(self._get(self.boss).status_code, 200)
        with self.assertRaises(PermissionDenied):
            self._get(User.objects.create_user('plain', password='x'))
