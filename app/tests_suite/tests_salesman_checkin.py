"""Salesman item 8: dukan par GPS check-in.

Run:  python manage.py test app.tests_suite.tests_salesman_checkin

NOTE: Django project (settings / manage.py) zip mein nahi tha, is liye ye tests chalaye nahi gaye.
"""
from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.models import Customer
from app.models.trade.routes import Route, RouteStop, RouteVisit
from app.security.salesman_access import today
from app.utils.salesman_checkin import check_in
from app.utils.salesman_orders import SalesmanOrderError
from app.utils.salesman_report import route_stats

LAT, LNG = 30.297800, 71.935100


def north(metres):
    return LAT + metres / 111195.0, LNG


class SalesmanCheckinTests(TestCase):
    def setUp(self):
        self.sm = User.objects.create_user('ali', password='x')
        self.sm.groups.add(Group.objects.get_or_create(name='Salesman')[0])
        self.route = Route.objects.create(name='R', salesman=self.sm, days='mon,tue,wed,thu,fri,sat,sun')
        self.shop = Customer.objects.create(name='Shop', customer_code='W-1', customer_type='wholesale',
                                            shop_lat=LAT, shop_lng=LNG)
        self.bare = Customer.objects.create(name='Bare', customer_code='W-3', customer_type='wholesale')
        self.other = Customer.objects.create(name='Far', customer_code='W-2', customer_type='wholesale',
                                             shop_lat=LAT, shop_lng=LNG)
        RouteStop(route=self.route, customer=self.shop, sequence=1).save()
        RouteStop(route=self.route, customer=self.bare, sequence=2).save()

    def test_near_shop_is_verified(self):
        v = check_in(self.sm, self.shop, *north(80), accuracy=15)
        self.assertEqual(v.check_status, 'verified')
        self.assertLessEqual(v.check_distance_m, 85)
        self.assertEqual(v.status, 'pending')            # visit ka status nahi badalta
        self.assertIsNotNone(v.check_at)

    def test_far_from_shop_is_flagged_not_blocked(self):
        v = check_in(self.sm, self.shop, *north(900), accuracy=15)
        self.assertEqual(v.check_status, 'far')
        self.assertGreater(v.check_distance_m, 200)
        self.assertEqual(RouteVisit.objects.get(pk=v.pk).status, 'pending')

    def test_weak_gps_and_retry_can_verify(self):
        v = check_in(self.sm, self.shop, *north(900), accuracy=600)
        self.assertEqual(v.check_status, 'weak_gps')
        v = check_in(self.sm, self.shop, *north(30), accuracy=10)
        self.assertEqual(v.check_status, 'verified')

    def test_shop_without_location(self):
        v = check_in(self.sm, self.bare, *north(10), accuracy=10)
        self.assertEqual(v.check_status, 'no_shop_location')
        self.assertIsNone(v.check_distance_m)

    def test_verified_is_not_overwritten(self):
        check_in(self.sm, self.shop, *north(50), accuracy=10)
        v = check_in(self.sm, self.shop, *north(3000), accuracy=10)
        self.assertEqual(v.check_status, 'verified')
        self.assertTrue(v.already_checked_in)
        self.assertEqual(RouteVisit.objects.filter(customer=self.shop).count(), 1)

    def test_shop_outside_route_refused(self):
        with self.assertRaises(SalesmanOrderError):
            check_in(self.sm, self.other, LAT, LNG, accuracy=10)
        self.assertFalse(RouteVisit.objects.filter(customer=self.other).exists())

    def test_bad_coordinates_refused(self):
        for bad in ((0, 0), ('x', 'y'), (95, 10)):
            with self.assertRaises(SalesmanOrderError):
                check_in(self.sm, self.shop, *bad)
        self.assertFalse(RouteVisit.objects.exists())

    # ---- view
    def test_view_returns_json_and_is_post_only(self):
        self.client.force_login(self.sm)
        url = reverse('sm_check_in', args=[self.shop.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        lat, lng = north(60)
        r = self.client.post(url, {'lat': lat, 'lng': lng, 'accuracy': 12})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['status'], 'verified')
        r = self.client.post(url, {'lat': 'abc', 'lng': '1'})
        self.assertEqual(r.status_code, 400)

    def test_view_other_shop_404_and_non_salesman_403(self):
        self.client.force_login(self.sm)
        r = self.client.post(reverse('sm_check_in', args=[self.other.pk]), {'lat': LAT, 'lng': LNG})
        self.assertEqual(r.status_code, 404)
        nobody = User.objects.create_user('nobody', password='x')
        self.client.force_login(nobody)
        r = self.client.post(reverse('sm_check_in', args=[self.shop.pk]), {'lat': LAT, 'lng': LNG})
        self.assertEqual(r.status_code, 403)

    def test_route_page_shows_check_in_button(self):
        self.client.force_login(self.sm)
        r = self.client.get(reverse('sm_route_today') + '?route=%s' % self.route.pk)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'js-checkin')

    # ---- report
    def test_report_counts_each_shop_once(self):
        check_in(self.sm, self.shop, *north(50), accuracy=10)
        check_in(self.sm, self.bare, *north(10), accuracy=10)
        far_shop = Customer.objects.create(name='F', customer_code='W-4', customer_type='wholesale',
                                           shop_lat=LAT, shop_lng=LNG)
        RouteStop(route=self.route, customer=far_shop, sequence=3).save()
        check_in(self.sm, far_shop, *north(1500), accuracy=10)
        st = route_stats([self.sm], today(), today())
        self.assertEqual(st['gps_checked_shops'], 3)
        self.assertEqual(st['gps_verified_shops'], 1)
        self.assertEqual(st['gps_far_shops'], 1)
