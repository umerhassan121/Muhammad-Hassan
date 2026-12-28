"""
Salesman Route Step 1: Route / RouteStop / RouteVisit models aur admin route pages.

Run:  python manage.py test app.tests_suite.tests_salesman_routes

NOTE: Ye tests likhe gaye magar chalaye nahi gaye (is workspace mein Django install nahi tha).
Chalane par agar setUp ki kisi line par field ka naam alag nikle to wahan theek kar lein.
"""
from datetime import date

from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from app.models import Customer, SaleOrder, Warehouse
from app.models.trade.routes import Route, RouteStop, RouteVisit, day_code


class RouteModelTests(TestCase):
    def setUp(self):
        grp, _ = Group.objects.get_or_create(name='Salesman')
        self.sm = User.objects.create_user('sm1', password='x')
        self.sm.groups.add(grp)
        self.w1 = Customer.objects.create(name='Shop1', customer_code='W1', customer_type='wholesale')
        self.w2 = Customer.objects.create(name='Shop2', customer_code='W2', customer_type='wholesale')
        self.w3 = Customer.objects.create(name='Shop3', customer_code='W3', customer_type='wholesale')
        self.retail = Customer.objects.create(name='Retail', customer_code='R1')

    def test_old_customer_and_order_save_without_route(self):
        o = SaleOrder.objects.create(customer=self.retail, warehouse=Warehouse.objects.get_or_create(name='Main')[0])
        self.assertIsNone(o.route_id)
        self.assertIsNone(o.salesman_id)
        self.assertEqual(o.order_source, 'staff')

    def test_salesman_order_source_not_reset(self):
        o = SaleOrder.objects.create(customer=self.w1, warehouse=Warehouse.objects.get_or_create(name='Main')[0],
                                     order_source='salesman', salesman=self.sm,
                                     notes='SALESMAN ORDER')
        o.refresh_from_db()
        self.assertEqual(o.order_source, 'salesman')
        self.assertEqual(o.salesman_id, self.sm.pk)

    def test_three_stops_keep_order(self):
        r = Route.objects.create(name='Saddar Route', salesman=self.sm, days='mon,thu')
        RouteStop(route=r, customer=self.w2, sequence=1).save()
        RouteStop(route=r, customer=self.w3, sequence=2).save()
        RouteStop(route=r, customer=self.w1, sequence=3).save()
        got = [s.customer_id for s in Route.objects.get(pk=r.pk).stops.all()]
        self.assertEqual(got, [self.w2.pk, self.w3.pk, self.w1.pk])

    def test_retail_customer_rejected(self):
        r = Route.objects.create(name='R')
        with self.assertRaises(ValidationError):
            RouteStop(route=r, customer=self.retail, sequence=1).save()

    def test_shop_not_in_two_active_routes(self):
        a = Route.objects.create(name='A')
        b = Route.objects.create(name='B')
        RouteStop(route=a, customer=self.w1, sequence=1).save()
        with self.assertRaises(ValidationError):
            RouteStop(route=b, customer=self.w1, sequence=1).save()

    def test_shop_allowed_in_inactive_route(self):
        a = Route.objects.create(name='A')
        b = Route.objects.create(name='B', is_active=False)
        RouteStop(route=a, customer=self.w1, sequence=1).save()
        RouteStop(route=b, customer=self.w1, sequence=1).save()   # band route, theek
        b.is_active = True
        with self.assertRaises(ValidationError):
            b.clean()                                             # activate karte waqt error

    def test_same_shop_twice_in_route_blocked(self):
        a = Route.objects.create(name='A')
        RouteStop(route=a, customer=self.w1, sequence=1).save()
        with self.assertRaises(ValidationError):
            RouteStop(route=a, customer=self.w1, sequence=2).save()   # clean() ya constraint
        with self.assertRaises(ValidationError):
            RouteStop.objects.create(route=a, customer=self.w1, sequence=2)  # create() bhi save() se guzarta hai

    def test_days_helpers(self):
        r = Route(name='X', days='thu, MON ,zzz')
        self.assertEqual(r.days_list(), ['mon', 'thu'])
        self.assertTrue(r.runs_on(date(2026, 12, 7)))     # Monday
        self.assertFalse(r.runs_on(date(2026, 12, 8)))    # Tuesday
        self.assertEqual(day_code(date(2026, 12, 13)), 'sun')
        with self.assertRaises(ValidationError):
            r.clean()                                     # 'zzz' ghalat din

    def test_visit_defaults_and_unique(self):
        r = Route.objects.create(name='A', salesman=self.sm)
        v = RouteVisit.objects.create(visit_date=date(2026, 12, 8), route=r, customer=self.w1, salesman=self.sm)
        self.assertEqual(v.status, 'pending')
        self.assertIsNone(v.order_id)
        with self.assertRaises(IntegrityError), transaction.atomic():
            RouteVisit.objects.create(visit_date=date(2026, 12, 8), route=r, customer=self.w1)


class RouteAdminPageTests(TestCase):
    def setUp(self):
        grp, _ = Group.objects.get_or_create(name='Salesman')
        self.admin = User.objects.create_superuser('boss', 'b@x.com', 'pw')
        self.sm = User.objects.create_user('sm1', password='pw')
        self.sm.groups.add(grp)
        self.other = User.objects.create_user('plain', password='pw')       # Salesman group mein nahi
        self.shops = [Customer.objects.create(name='S%d' % i, customer_code='W%d' % i,
                                              customer_type='wholesale') for i in range(3)]

    def _create(self, **kw):
        data = {'action': 'save', 'name': 'Saddar Route', 'salesman': self.sm.pk, 'days': ['mon', 'thu']}
        data.update(kw)
        return self.client.post(reverse('route_create'), data)

    def test_needs_login_and_admin(self):
        self.assertEqual(self.client.get(reverse('route_list')).status_code, 302)
        self.client.login(username='sm1', password='pw')
        self.assertEqual(self.client.get(reverse('route_list')).status_code, 403)

    def test_create_route_add_stops_and_reorder(self):
        self.client.login(username='boss', password='pw')
        resp = self._create()
        route = Route.objects.get(name='Saddar Route')
        self.assertRedirects(resp, reverse('route_edit', args=[route.pk]))
        self.assertEqual(route.days, 'mon,thu')
        self.assertEqual(route.salesman_id, self.sm.pk)
        url = reverse('route_edit', args=[route.pk])
        for s in self.shops:
            self.client.post(url, {'action': 'add_stop', 'customer': s.pk})
        self.assertEqual([x.customer_id for x in route.stops.all()], [s.pk for s in self.shops])
        # 3rd dukan ko upar karein -> ab 2nd jagah par
        third = route.stops.get(customer=self.shops[2])
        self.client.post(url, {'action': 'move_up', 'stop': third.pk})
        got = [x.customer_id for x in Route.objects.get(pk=route.pk).stops.all()]
        self.assertEqual(got, [self.shops[0].pk, self.shops[2].pk, self.shops[1].pk])
        # dobara kholein to wohi tarteeb dikhe
        page = self.client.get(url)
        self.assertEqual([s.customer_id for s in page.context['stops']], got)
        # remove ke baad tarteeb 1,2 rahe
        first = route.stops.get(customer=self.shops[0])
        self.client.post(url, {'action': 'remove_stop', 'stop': first.pk})
        self.assertEqual(list(route.stops.values_list('sequence', flat=True)), [1, 2])

    def test_salesman_must_be_in_group(self):
        self.client.login(username='boss', password='pw')
        resp = self._create(salesman=self.other.pk)
        self.assertEqual(resp.status_code, 200)               # form wapas, error ke sath
        self.assertFalse(Route.objects.filter(name='Saddar Route').exists())

    def test_retail_and_double_route_blocked_in_ui(self):
        retail = Customer.objects.create(name='Ret', customer_code='R9')
        self.client.login(username='boss', password='pw')
        self._create()
        self._create(name='Doosra Route')
        a = Route.objects.get(name='Saddar Route')
        b = Route.objects.get(name='Doosra Route')
        self.client.post(reverse('route_edit', args=[a.pk]), {'action': 'add_stop', 'customer': self.shops[0].pk})
        self.client.post(reverse('route_edit', args=[b.pk]), {'action': 'add_stop', 'customer': self.shops[0].pk})
        self.client.post(reverse('route_edit', args=[a.pk]), {'action': 'add_stop', 'customer': retail.pk})
        self.assertEqual(a.stops.count(), 1)
        self.assertEqual(b.stops.count(), 0)
