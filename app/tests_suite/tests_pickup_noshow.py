from datetime import timedelta
from types import SimpleNamespace

from django.contrib.auth.models import User
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from app.customer import marketplace_alerts, pickup_code
from app.models import CustomerNotification, DeliveryInfo, Notification, OrderTracking, SaleOrder
from app.tests_suite.tests_vendor_orders import OrdersBase
from app.utils import marketplace_alert_rules as ar
from app.utils.notification_rules import render_event


class PickupNoShowRulesTests(SimpleTestCase):
    def test_stages_follow_minutes(self):
        self.assertIsNone(ar.pickup_noshow_stage(None))
        self.assertIsNone(ar.pickup_noshow_stage(0))
        self.assertIsNone(ar.pickup_noshow_stage(ar.PICKUP_REMIND_MIN - 1))
        self.assertEqual(ar.pickup_noshow_stage(ar.PICKUP_REMIND_MIN), 'customer')
        self.assertEqual(ar.pickup_noshow_stage(ar.PICKUP_VENDOR_MIN), 'vendor')
        self.assertEqual(ar.pickup_noshow_stage(ar.PICKUP_ADMIN_MIN), 'admin')
        self.assertEqual(ar.pickup_noshow_stage(10_000), 'admin')

    def test_order_of_thresholds(self):
        self.assertLess(ar.PICKUP_REMIND_MIN, ar.PICKUP_VENDOR_MIN)
        self.assertLess(ar.PICKUP_VENDOR_MIN, ar.PICKUP_ADMIN_MIN)


class PickupCodeAndEventTests(SimpleTestCase):
    def _order(self, pk=11, no='SO-11'):
        return SimpleNamespace(pk=pk, order_no=no)

    def test_customer_code_is_stable_4_digits_and_not_rider_code(self):
        o = self._order()
        c = pickup_code.customer_code_for(o)
        self.assertRegex(c, r'^\d{4}$')
        self.assertEqual(c, pickup_code.customer_code_for(self._order()))
        # rider wale code se alag (kam az kam kisi order par farq aata hai)
        self.assertTrue(any(pickup_code.customer_code_for(self._order(i, f'SO-{i}')) !=
                            pickup_code.code_for(self._order(i, f'SO-{i}')) for i in range(1, 30)))

    def test_events_render(self):
        ctx = {'order_no': 'SO-1', 'store': 'Pizza Hub', 'minutes': 95, 'code': '1234'}
        for ev in ('pickup_reminder_customer', 'pickup_not_collected_vendor', 'pickup_not_collected_admin'):
            r = render_event(ev, ctx)
            self.assertIn('SO-1', r['title'])
            self.assertTrue(r['group_key'])


class PickupNoShowFlowTests(OrdersBase):
    """Asli order par: 60 / 120 / 240 minute, ek hi dafa, aur jo order pickup nahi un par kuch nahi."""

    def setUp(self):
        super().setUp()
        User.objects.create_superuser('boss', 'b@example.com', 'x-Pass-12345')

    def ready(self, minutes, notes='Delivery: pickup', **kw):
        o = self.order(status='ready', **kw)
        SaleOrder.objects.filter(pk=o.pk).update(notes=notes, ready_at=timezone.now() - timedelta(minutes=minutes))
        return o

    def count(self, event):
        return Notification.objects.filter(event=event).count()

    def test_stages_and_only_once(self):
        o = self.ready(59)
        self.assertEqual(marketplace_alerts.check_pickup_noshow(), {'customer': 0, 'vendor': 0, 'admin': 0})
        SaleOrder.objects.filter(pk=o.pk).update(ready_at=timezone.now() - timedelta(minutes=65))
        self.assertEqual(marketplace_alerts.check_pickup_noshow(), {'customer': 1, 'vendor': 0, 'admin': 0})
        inbox = CustomerNotification.objects.filter(customer=o.customer, kind='pickup_reminder')
        self.assertIn(pickup_code.customer_code_for(o), inbox.get().body)
        SaleOrder.objects.filter(pk=o.pk).update(ready_at=timezone.now() - timedelta(minutes=250))
        self.assertEqual(marketplace_alerts.check_pickup_noshow(), {'customer': 0, 'vendor': 1, 'admin': 1})
        self.assertEqual(marketplace_alerts.check_pickup_noshow(), {'customer': 0, 'vendor': 0, 'admin': 0})
        self.assertEqual(inbox.count(), 1)
        self.assertTrue(self.count('pickup_not_collected_vendor'))
        self.assertEqual(self.count('pickup_not_collected_admin'), 1)

    def test_no_alert_for_delivery_closed_or_very_old_orders(self):
        self.ready(90, notes='Delivery: standard')
        self.ready(3 * 24 * 60)
        done = self.ready(90)
        SaleOrder.objects.filter(pk=done.pk).update(status='delivered')
        collected = self.ready(90)
        OrderTracking.objects.create(sale_order=collected, status='picked_up')
        self.assertEqual(marketplace_alerts.check_pickup_noshow(), {'customer': 0, 'vendor': 0, 'admin': 0})

    def test_admin_marked_shop_pickup(self):
        o = self.order(status='confirmed')
        DeliveryInfo.objects.create(sale_order=o, delivery_type='customer_pickup', status='assigned',
                                    pickup_ready_at=timezone.now() - timedelta(minutes=61))
        self.assertEqual(marketplace_alerts.check_pickup_noshow()['customer'], 1)

    def test_vendor_page_shows_customer_code_and_no_rider_needed(self):
        o = self.ready(90)
        self.client.force_login(self.a.user)
        r = self.client.get(reverse('vendor_orders') + '?tab=active')
        self.assertContains(r, pickup_code.customer_code_for(o))
        self.assertEqual(marketplace_alerts.check_live_orders()['rider_needed'], 0)
