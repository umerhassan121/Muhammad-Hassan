"""
Phase V-B tests (web parity Step 7): vendor menu + orders ke extras API.
Item schedule, menu quality, product options, disputes, order item badalna/hatana, bari gari, busy mode.

Run:  python manage.py test app.tests_suite.tests_vendor_extras_api
Asli push / FCM ko koi call nahi jati (push_async mock hota hai).
"""
import json
from decimal import Decimal
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from app.customer import views_vendor_api as api
from app.models import (Customer, Inventory, OrderDispute, Product, ProductOptionGroup, ProductSchedule,
                        SaleOrder, SaleOrderItem, Warehouse)
from app.tests_suite.tests_vendor_api import PHONE_A, PHONE_B, make_vendor

LOCMEM = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}


@override_settings(CACHES=LOCMEM)
class ExtrasBase(TestCase):
    def setUp(self):
        self.wh = Warehouse.objects.create(name='Main')
        self.customer = Customer.objects.create(name='Zara Khan', contact_number='03003333333', address='Lahore')
        self.a = make_vendor('Ali Store', PHONE_A)
        self.b = make_vendor('Bilal Store', PHONE_B)
        self.n = 0
        mock.patch('app.vendor_push.push_async').start()
        mock.patch('app.rider_push.push_async').start()
        self.addCleanup(mock.patch.stopall)

    def bearer(self, profile):
        return {'HTTP_AUTHORIZATION': 'Bearer ' + api._make_token(profile)}

    def get(self, name, profile=None, args=None, qs=''):
        return self.client.get(reverse(name, args=args or []) + qs, **self.bearer(profile or self.a))

    def post(self, name, data, profile=None, args=None):
        return self.client.post(reverse(name, args=args or []), json.dumps(data),
                                content_type='application/json', **self.bearer(profile or self.a))

    def product(self, profile=None, name=None, stock=50, status='approved', **kw):
        self.n += 1
        p = Product.objects.create(name=name or f'P{self.n}', vendor=(profile or self.a).vendor,
                                   approval_status=status, **kw)
        Inventory.objects.create(product=p, warehouse=self.wh, stock=stock)
        return p

    def order(self, profile=None, status='confirmed', products=()):
        self.n += 1
        o = SaleOrder.objects.create(customer=self.customer, warehouse=self.wh, status=status,
                                     vendor=(profile or self.a).vendor, payment_method='cod',
                                     order_date=timezone.now(), order_no=f'EX{self.n:04d}')
        for p in products:
            SaleOrderItem.objects.create(order=o, product=p, qty=1, price=Decimal('100'), total_amt=Decimal('100'))
        return o


class AuthTests(ExtrasBase):
    def test_all_routes_need_login(self):
        o = self.order()
        for name, args in [('vendor_api_item_schedule', []), ('vendor_api_menu_quality', []),
                           ('vendor_api_disputes', []), ('vendor_api_pause', []),
                           ('vendor_api_order_items', [o.pk]), ('vendor_api_big_vehicle', [o.pk])]:
            r = self.client.get(reverse(name, args=args))
            self.assertEqual(r.status_code, 401, name)


class ScheduleTests(ExtrasBase):
    def test_list_save_clear(self):
        p = self.product(name='Chai')
        r = self.get('vendor_api_item_schedule')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['total'], 1)
        r = self.post('vendor_api_item_schedule', {'product_id': p.pk, 'avail_from': '07:00', 'avail_to': '11:00', 'days': [0, 1]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(ProductSchedule.objects.filter(product=p).exists())
        self.assertTrue(r.json()['item']['has_schedule'])
        r = self.post('vendor_api_item_schedule', {'product_id': p.pk, 'clear': True})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(ProductSchedule.objects.filter(product=p).exists())

    def test_one_time_missing_is_error(self):
        p = self.product()
        r = self.post('vendor_api_item_schedule', {'product_id': p.pk, 'avail_from': '07:00'})
        self.assertEqual(r.status_code, 400)

    def test_other_vendor_product_404(self):
        p = self.product(profile=self.b)
        r = self.post('vendor_api_item_schedule', {'product_id': p.pk, 'avail_from': '07:00', 'avail_to': '09:00'})
        self.assertEqual(r.status_code, 404)


class MenuQualityTests(ExtrasBase):
    def test_weak_items_listed(self):
        self.product(name='x')
        r = self.get('vendor_api_menu_quality')
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d['summary']['items'], 1)
        self.assertEqual(len(d['items']), 1)
        self.assertIn('photo', d['items'][0]['issues'])

    def test_other_vendor_not_counted(self):
        self.product(profile=self.b)
        self.assertEqual(self.get('vendor_api_menu_quality').json()['summary']['items'], 0)


class OptionsTests(ExtrasBase):
    def test_group_option_flow(self):
        p = self.product()
        r = self.post('vendor_api_product_options', {'action': 'add_group', 'name': 'Size', 'kind': 'single'}, args=[p.pk])
        self.assertEqual(r.status_code, 200, r.content)
        gid = r.json()['groups'][0]['id']
        r = self.post('vendor_api_product_options', {'action': 'add_option', 'group_id': gid, 'name': 'Large', 'extra_price': '50'}, args=[p.pk])
        self.assertEqual(r.status_code, 200, r.content)
        opt = r.json()['groups'][0]['options'][0]
        self.assertEqual(opt['extra_price'], 50)
        r = self.post('vendor_api_product_options', {'action': 'toggle_option', 'option_id': opt['id']}, args=[p.pk])
        self.assertFalse(r.json()['groups'][0]['options'][0]['is_available'])
        r = self.post('vendor_api_product_options', {'action': 'delete_group', 'group_id': gid}, args=[p.pk])
        self.assertEqual(r.json()['groups'], [])

    def test_bad_price_and_foreign_product(self):
        p = self.product()
        g = ProductOptionGroup.objects.create(product=p, name='Size')
        r = self.post('vendor_api_product_options', {'action': 'add_option', 'group_id': g.pk, 'name': 'X', 'extra_price': '-5'}, args=[p.pk])
        self.assertEqual(r.status_code, 400)
        other = self.product(profile=self.b)
        self.assertEqual(self.get('vendor_api_product_options', args=[other.pk]).status_code, 404)


class DisputeTests(ExtrasBase):
    def make_dispute(self, profile=None):
        o = self.order(profile=profile, status='delivered', products=[self.product(profile=profile)])
        return OrderDispute.objects.create(sale_order=o, customer=self.customer, vendor=(profile or self.a).vendor,
                                           reason='other', description='Saman kharab tha')

    def test_list_detail_reply_once(self):
        dp = self.make_dispute()
        r = self.get('vendor_api_disputes')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['pending'], 1)
        self.assertEqual(r.json()['items'][0]['customer'], 'Zara K.')      # privacy: surname ka pehla harf
        r = self.get('vendor_api_dispute_detail', args=[dp.pk])
        self.assertTrue(r.json()['dispute']['needs_response'])
        r = self.post('vendor_api_dispute_detail', {'response': 'Humne theek saman bheja tha'}, args=[dp.pk])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()['dispute']['responded'])
        r = self.post('vendor_api_dispute_detail', {'response': 'dobara'}, args=[dp.pk])
        self.assertEqual(r.status_code, 400)

    def test_empty_reply_rejected(self):
        dp = self.make_dispute()
        self.assertEqual(self.post('vendor_api_dispute_detail', {'response': '  '}, args=[dp.pk]).status_code, 400)

    def test_other_vendor_cannot_see(self):
        dp = self.make_dispute(profile=self.b)
        self.assertEqual(self.get('vendor_api_dispute_detail', args=[dp.pk]).status_code, 404)
        self.assertEqual(self.get('vendor_api_disputes').json()['items'], [])

    def test_photo_reply_multipart(self):
        dp = self.make_dispute()
        img = SimpleUploadedFile('p.jpg', b'\xff\xd8\xff\xe0' + b'0' * 50, content_type='image/jpeg')
        r = self.client.post(reverse('vendor_api_dispute_detail', args=[dp.pk]),
                             {'response': 'photo ke sath', 'photo': img}, **self.bearer(self.a))
        # photo check web wala hi hai: sahi image na ho to saaf 400, warna 200 - dono mein koi crash nahi
        self.assertIn(r.status_code, (200, 400))


class OrderItemTests(ExtrasBase):
    def test_remove_and_replace(self):
        p1, p2, alt = self.product(name='A'), self.product(name='B'), self.product(name='C')
        o = self.order(products=[p1, p2])
        d = self.get('vendor_api_order_items', args=[o.pk]).json()
        self.assertTrue(d['editable'])
        self.assertTrue(d['can_remove'])
        item_id = d['items'][0]['id']
        r = self.post('vendor_api_order_items', {'item_id': item_id, 'change': 'replace', 'product_id': alt.pk}, args=[o.pk])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(o.items.filter(product=alt).exists())
        item2 = o.items.exclude(product=alt).first()
        r = self.post('vendor_api_order_items', {'item_id': item2.pk, 'change': 'remove'}, args=[o.pk])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(o.items.count(), 1)

    def test_cannot_remove_last_item_or_after_ready(self):
        p1 = self.product()
        o = self.order(products=[p1])
        it = o.items.first()
        self.assertEqual(self.post('vendor_api_order_items', {'item_id': it.pk, 'change': 'remove'}, args=[o.pk]).status_code, 409)
        o.status = 'ready'
        o.save(update_fields=['status'])
        d = self.get('vendor_api_order_items', args=[o.pk]).json()
        self.assertFalse(d['editable'])

    def test_other_vendor_order_404(self):
        o = self.order(profile=self.b, products=[self.product(profile=self.b)])
        self.assertEqual(self.get('vendor_api_order_items', args=[o.pk]).status_code, 404)

    def test_detail_has_item_id_and_flag(self):
        o = self.order(products=[self.product()])
        d = self.get('vendor_api_order_detail', args=[o.pk]).json()['order']
        self.assertIn('id', d['items'][0])
        self.assertTrue(d['can_change_items'])
        self.assertIn('big_vehicle', d)


class BigVehicleTests(ExtrasBase):
    def test_propose_withdraw_flow(self):
        o = self.order(products=[self.product()])
        d = self.get('vendor_api_big_vehicle', args=[o.pk]).json()
        self.assertTrue(d['big_vehicle']['can_propose'])
        r = self.post('vendor_api_big_vehicle', {'intent': 'propose', 'vehicle_type': 'Suzuki', 'fee': '500'}, args=[o.pk])
        self.assertEqual(r.status_code, 200, r.content)
        o.refresh_from_db()
        self.assertEqual(o.big_vehicle_state, 'proposed')
        self.assertEqual(o.big_vehicle_fee, Decimal('500'))
        r = self.post('vendor_api_big_vehicle', {'intent': 'rider'}, args=[o.pk])
        self.assertEqual(r.status_code, 200, r.content)
        o.refresh_from_db()
        self.assertEqual(o.big_vehicle_state, '')

    def test_bad_fee_and_pending_order(self):
        o = self.order(products=[self.product()])
        self.assertEqual(self.post('vendor_api_big_vehicle', {'intent': 'propose', 'vehicle_type': 'Suzuki', 'fee': 'abc'}, args=[o.pk]).status_code, 409)
        self.assertEqual(self.post('vendor_api_big_vehicle', {'intent': 'propose', 'vehicle_type': 'Suzuki', 'fee': '0'}, args=[o.pk]).status_code, 409)
        pend = self.order(status='pending', products=[self.product()])
        self.assertEqual(self.post('vendor_api_big_vehicle', {'intent': 'propose', 'vehicle_type': 'Suzuki', 'fee': '500'}, args=[pend.pk]).status_code, 409)

    def test_other_vendor_404(self):
        o = self.order(profile=self.b, products=[self.product(profile=self.b)])
        self.assertEqual(self.get('vendor_api_big_vehicle', args=[o.pk]).status_code, 404)
        self.assertEqual(self.post('vendor_api_big_vehicle', {'intent': 'propose', 'vehicle_type': 'X', 'fee': '5'}, args=[o.pk]).status_code, 404)


class PauseTests(ExtrasBase):
    def test_pause_and_resume(self):
        self.assertFalse(self.get('vendor_api_pause').json()['paused'])
        r = self.post('vendor_api_pause', {'minutes': 30})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()['paused'])
        self.a.refresh_from_db()
        self.assertTrue(self.a.is_paused)
        r = self.post('vendor_api_pause', {'minutes': 0})
        self.assertFalse(r.json()['paused'])

    def test_invalid_minutes(self):
        self.assertEqual(self.post('vendor_api_pause', {'minutes': 7}).status_code, 400)
        self.assertEqual(self.post('vendor_api_pause', {'minutes': 'x'}).status_code, 400)
