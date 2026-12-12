"""
Guest Step 6: bade guest order ka asal hold (SaleOrder.awaiting_call).

Run:  python manage.py test app.tests_suite.tests_guest_hold -v 2
"""
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse
from django.utils.timezone import now

from app.customer import store_orders
from app.models import SaleOrder
from app.tests_suite.tests_guest_order import GuestBase
from app.tests_suite.tests_vendor_orders import OrdersBase


class VendorHidesHeldOrdersTests(OrdersBase):
    """Hold wala order vendor ki list / poll / counts / detail / action kisi mein nahi aana chahiye."""

    def setUp(self):
        super().setUp()
        self.held = self.order()
        SaleOrder.objects.filter(pk=self.held.pk).update(awaiting_call=True)
        self.normal = self.order()

    def test_list_hides_held_order(self):
        ids = [o['id'] for o in self.lj(tab='new')['orders']]
        self.assertIn(self.normal.pk, ids)
        self.assertNotIn(self.held.pk, ids)

    def test_tab_counts_skip_held_order(self):
        tabs = {t['key']: t['count'] for t in self.lj(tab='new')['tabs']}
        self.assertEqual(tabs['new'], 1)

    def test_poll_skips_held_order(self):
        j = self.poll().json()
        self.assertEqual(j['new'], 1)
        self.assertEqual(j['latest_id'], self.normal.pk)

    def test_vendor_cannot_accept_held_order(self):
        r = self.act(self.held, 'accept')
        self.assertEqual(r.status_code, 404)
        self.held.refresh_from_db()
        self.assertEqual(self.held.status, 'pending')

    def test_vendor_cannot_open_held_order_detail(self):
        r = self.client.get(reverse('vendor_api_order_detail', args=[self.held.pk]), **self.bearer(self.a))
        self.assertEqual(r.status_code, 404)

    def test_after_release_vendor_sees_it(self):
        SaleOrder.objects.filter(pk=self.held.pk).update(awaiting_call=False)
        ids = [o['id'] for o in self.lj(tab='new')['orders']]
        self.assertIn(self.held.pk, ids)
        self.assertEqual(self.poll().json()['new'], 2)

    def test_action_layer_also_refuses_held_order(self):
        """Agar koi dusra raasta (web portal) order tak pohonche to bhi action nahi chalta."""
        self.held.refresh_from_db()
        with self.assertRaises(store_orders.OrderActionError):
            store_orders.apply_vendor_action(self.held, 'accept', user=None)

    def test_held_order_never_expires(self):
        SaleOrder.objects.filter(pk=self.held.pk).update(created_at=now() - timedelta(days=2))
        with mock.patch.object(store_orders, 'accept_timeout_minutes', return_value=5):
            store_orders.expire_unaccepted_orders()
        self.held.refresh_from_db()
        self.assertEqual(self.held.status, 'pending')

    def test_deadline_starts_after_call_confirm(self):
        order = SaleOrder.objects.get(pk=self.held.pk)
        confirmed = now()
        order.awaiting_call = False
        order.call_confirmed_at = confirmed
        order.save()
        SaleOrder.objects.filter(pk=order.pk).update(created_at=confirmed - timedelta(hours=3))
        order.refresh_from_db()
        with mock.patch.object(store_orders, 'accept_timeout_minutes', return_value=10):
            self.assertEqual(store_orders.accept_deadline(order), confirmed + timedelta(minutes=10))


@override_settings(GUEST_CONFIRM_ABOVE=10)
class GuestHoldFlowTests(GuestBase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser('boss', 'boss@example.com', 'pass12345')

    def big_order(self):
        r = self.order()
        self.assertEqual(r.status_code, 201, r.content)
        return SaleOrder.objects.get(pk=r.json()['order']['id'])

    def test_big_order_is_held_and_vendor_not_notified(self):
        with mock.patch.object(store_orders, 'notify_vendor_new_order') as notify, \
                self.captureOnCommitCallbacks(execute=True):
            order = self.big_order()
        self.assertTrue(order.awaiting_call)
        self.assertIn('CONFIRM BY CALL', order.notes)           # purana nishan bhi barqarar
        notify.assert_not_called()

    @override_settings(GUEST_CONFIRM_ABOVE=0)
    def test_small_order_not_held_and_vendor_notified(self):
        with mock.patch.object(store_orders, 'notify_vendor_new_order') as notify, \
                self.captureOnCommitCallbacks(execute=True):
            order = self.big_order()
        self.assertFalse(order.awaiting_call)
        notify.assert_called_once()

    def test_call_confirm_releases_hold_and_notifies_vendor(self):
        order = self.big_order()
        self.client.force_login(self.admin)
        with mock.patch.object(store_orders, 'notify_vendor_new_order') as notify, \
                self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(reverse('guest_order_confirm_call', args=[order.pk]))
        self.assertEqual(r.status_code, 302)
        order.refresh_from_db()
        self.assertFalse(order.awaiting_call)
        self.assertIsNotNone(order.call_confirmed_at)
        self.assertIn('CALL CONFIRMED', order.notes)
        notify.assert_called_once()

    def test_confirm_twice_notifies_once(self):
        order = self.big_order()
        self.client.force_login(self.admin)
        with mock.patch.object(store_orders, 'notify_vendor_new_order') as notify, \
                self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('guest_order_confirm_call', args=[order.pk]))
            self.client.post(reverse('guest_order_confirm_call', args=[order.pk]))
        notify.assert_called_once()

    def test_admin_cancel_clears_flag(self):
        order = self.big_order()
        self.client.force_login(self.admin)
        self.client.post(reverse('sale_order_quick_status', args=[order.pk, 'cancelled']))
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertFalse(order.awaiting_call)

    def test_confirm_on_cancelled_order_does_not_notify_vendor(self):
        order = self.big_order()
        SaleOrder.objects.filter(pk=order.pk).update(status='cancelled')
        self.client.force_login(self.admin)
        with mock.patch.object(store_orders, 'notify_vendor_new_order') as notify, \
                self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('guest_order_confirm_call', args=[order.pk]))
        notify.assert_not_called()
        order.refresh_from_db()
        self.assertFalse(order.awaiting_call)

    def test_legacy_notes_only_order_can_still_be_confirmed(self):
        """Purana order (flag se pehle): sirf notes mein nishan, awaiting_call False. Admin confirm chalta rahe, vendor ko dobara notification nahi."""
        order = self.big_order()
        SaleOrder.objects.filter(pk=order.pk).update(awaiting_call=False)
        self.client.force_login(self.admin)
        with mock.patch.object(store_orders, 'notify_vendor_new_order') as notify, \
                self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('guest_order_confirm_call', args=[order.pk]))
        order.refresh_from_db()
        self.assertIn('CALL CONFIRMED', order.notes)
        notify.assert_not_called()
