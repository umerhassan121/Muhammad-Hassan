"""
Guest ko WhatsApp order updates (Step 5): received / onway / delivered, sirf GST- customer ko, dedupe ke saath.
Meta ko asal call nahi jati: whatsapp_otp.send_template / _post mock hain.

Run:  python manage.py test app.tests_suite.tests_guest_whatsapp -v 2
"""
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from app.customer import customer_push, guest_whatsapp
from app.models import SaleOrder
from app.tests_suite.tests_guest_order import GuestBase
from app.utils import whatsapp_otp

TPL = dict(WHATSAPP_GUEST_RECEIVED_TEMPLATE='g_received', WHATSAPP_GUEST_ONWAY_TEMPLATE='g_onway',
           WHATSAPP_GUEST_DELIVERED_TEMPLATE='g_delivered')
SEND = 'app.utils.whatsapp_otp.send_template'


def _sync(fn):
    fn()


@override_settings(WHATSAPP_PHONE_NUMBER_ID='123', WHATSAPP_ACCESS_TOKEN='secret-token-xyz')
class SendTemplateTests(SimpleTestCase):
    def test_payload_has_name_language_and_params(self):
        with mock.patch.object(whatsapp_otp, '_post', return_value=(True, '')) as post:
            ok, err = whatsapp_otp.send_template('03451234567', 'g_received', ['ORD-1', 'https://x/t/'])
        self.assertTrue(ok)
        payload = post.call_args[0][0]
        self.assertEqual(payload['to'], '923451234567')
        self.assertEqual(payload['template']['name'], 'g_received')
        params = payload['template']['components'][0]['parameters']
        self.assertEqual([p['text'] for p in params], ['ORD-1', 'https://x/t/'])

    def test_token_not_in_payload(self):
        with mock.patch.object(whatsapp_otp, '_post', return_value=(True, '')) as post:
            whatsapp_otp.send_template('03451234567', 'g_received', ['A', 'B'])
        self.assertNotIn('secret-token-xyz', str(post.call_args))

    def test_empty_template_or_bad_phone_sends_nothing(self):
        with mock.patch.object(whatsapp_otp, '_post') as post:
            self.assertFalse(whatsapp_otp.send_template('03451234567', '', ['A'])[0])
            self.assertFalse(whatsapp_otp.send_template('12', 'g_received', ['A'])[0])
        post.assert_not_called()

    @override_settings(WHATSAPP_ACCESS_TOKEN='')
    def test_not_configured(self):
        with mock.patch.object(whatsapp_otp, '_post') as post:
            self.assertFalse(whatsapp_otp.send_template('03451234567', 'g_received', ['A'])[0])
        post.assert_not_called()


@override_settings(**TPL)
class GuestWhatsappTests(GuestBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        p = mock.patch.object(guest_whatsapp, '_spawn', _sync)       # thread ki jagah foran (test mein)
        p.start()
        self.addCleanup(p.stop)

    def guest_order(self):
        with self.captureOnCommitCallbacks(execute=True), mock.patch(SEND, return_value=(True, '')):
            r = self.order()
        self.assertEqual(r.status_code, 201, r.content)
        return SaleOrder.objects.get(pk=r.json()['order']['id'])

    def event(self, order, name):
        with self.captureOnCommitCallbacks(execute=True):
            customer_push.notify_order_event(order.pk, name)

    def test_received_message_on_guest_order(self):
        with self.captureOnCommitCallbacks(execute=True), mock.patch(SEND, return_value=(True, '')) as m:
            r = self.order()
        order = SaleOrder.objects.get(pk=r.json()['order']['id'])
        m.assert_called_once()
        phone, template, params = m.call_args[0]
        self.assertEqual(template, 'g_received')
        self.assertEqual(phone, order.customer.contact_number)
        self.assertEqual(params[0], order.order_no)
        self.assertIn('/shop/track/g/', params[1])

    def test_onway_and_delivered_go_to_guest(self):
        order = self.guest_order()
        with mock.patch(SEND, return_value=(True, '')) as m:
            self.event(order, 'order_on_the_way')
            self.event(order, 'order_delivered')
        self.assertEqual([c[0][1] for c in m.call_args_list], ['g_onway', 'g_delivered'])
        self.assertIn('/shop/track/g/', m.call_args_list[0][0][2][1])

    def test_same_event_twice_sends_once(self):
        order = self.guest_order()
        with mock.patch(SEND, return_value=(True, '')) as m:
            self.event(order, 'order_delivered')
            self.event(order, 'order_delivered')
        self.assertEqual(m.call_count, 1)

    def test_other_push_events_send_nothing(self):
        order = self.guest_order()
        with mock.patch(SEND, return_value=(True, '')) as m:
            for ev in ('order_accepted', 'order_ready', 'rider_assigned', 'order_cancelled'):
                self.event(order, ev)
        m.assert_not_called()

    def test_registered_customer_gets_no_whatsapp(self):
        self.fill()
        r = self.place()
        self.assertEqual(r.status_code, 201, r.content)
        order = SaleOrder.objects.get(pk=r.json()['order']['id'])
        self.assertFalse(order.customer.customer_code.startswith('GST-'))
        with mock.patch(SEND, return_value=(True, '')) as m:
            self.event(order, 'order_on_the_way')
            self.event(order, 'order_delivered')
        m.assert_not_called()

    def test_failed_send_does_not_raise_and_can_retry(self):
        order = self.guest_order()
        with mock.patch(SEND, return_value=(False, 'boom')) as m:
            self.event(order, 'order_delivered')            # fail: koi exception nahi
        self.assertEqual(m.call_count, 1)
        with mock.patch(SEND, return_value=(True, '')) as m2:
            self.event(order, 'order_delivered')            # fail ke baad dobara koshish chal sakti hai
        self.assertEqual(m2.call_count, 1)

    def test_send_raising_never_breaks_flow(self):
        order = self.guest_order()
        with mock.patch(SEND, side_effect=RuntimeError('network')):
            self.event(order, 'order_delivered')            # exception bahar nahi aati

    def test_order_still_created_if_whatsapp_explodes(self):
        with self.captureOnCommitCallbacks(execute=True), mock.patch(SEND, side_effect=RuntimeError('x')):
            r = self.order()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(SaleOrder.objects.count(), 1)


class GuestWhatsappNoTemplatesTests(GuestBase):
    def test_without_settings_nothing_is_sent(self):
        with mock.patch.object(guest_whatsapp, '_spawn', _sync), mock.patch(SEND) as m:
            with self.captureOnCommitCallbacks(execute=True):
                r = self.order()
            order = SaleOrder.objects.get(pk=r.json()['order']['id'])
            with self.captureOnCommitCallbacks(execute=True):
                customer_push.notify_order_event(order.pk, 'order_delivered')
        m.assert_not_called()
        self.assertEqual(r.status_code, 201)

    @override_settings(WHATSAPP_GUEST_DELIVERED_TEMPLATE='g_delivered')
    def test_only_configured_events_go(self):
        with mock.patch.object(guest_whatsapp, '_spawn', _sync), mock.patch(SEND, return_value=(True, '')) as m:
            with self.captureOnCommitCallbacks(execute=True):
                r = self.order()
            order = SaleOrder.objects.get(pk=r.json()['order']['id'])
            with self.captureOnCommitCallbacks(execute=True):
                customer_push.notify_order_event(order.pk, 'order_on_the_way')
                customer_push.notify_order_event(order.pk, 'order_delivered')
        self.assertEqual([c[0][1] for c in m.call_args_list], ['g_delivered'])
