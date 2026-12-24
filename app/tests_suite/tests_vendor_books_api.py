"""Vendor app ki purchase / kharch / profit API."""
import json
import tempfile
import uuid

from django.contrib.auth.models import User
from django.utils import timezone

from app.customer import views_vendor_api as api
from app.customer.views_vendor_api.core import _make_staff_token, _make_token
from app.models import VendorExpense, VendorPurchase, VendorStaff
from .tests_vendor_purchases import Base


class BooksApiTests(Base):
    def call(self, method, path, body=None, token=None):
        headers = {'HTTP_AUTHORIZATION': f'Bearer {token or _make_token(self.profile)}'}
        if method == 'get':
            return self.client.get(path, **headers)
        return self.client.post(path, json.dumps(body or {}), content_type='application/json', **headers)

    def buy(self, **kw):
        body = {'product': self.product.pk, 'supplier': 'Ali', 'qty': '10', 'unit_cost': '100',
                'request_key': uuid.uuid4().hex, **kw}
        return self.call('post', '/api/vendor/purchases/', body)

    def test_bill_detail_and_pdf(self):
        self.buy(bill_key='b9', supplier='A & <B>')
        bill = self.call('get', '/api/vendor/purchases/bill/?bill_key=b9').json()['bill']
        self.assertEqual((bill['total'], len(bill['items'])), (1000.0, 1))
        pdf = self.call('get', '/api/vendor/purchases/bill/pdf/?bill_key=b9')
        self.assertTrue(pdf.content.startswith(b'%PDF'))
        self.assertEqual(self.call('get', '/api/vendor/purchases/bill/?bill_key=none').status_code, 400)

    def test_bill_photo_and_last_cost(self):
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image
        self.buy(bill_key='p1', unit_cost='100')
        self.buy(bill_key='p2', unit_cost='120')
        listed = self.call('get', '/api/vendor/purchases/').json()
        self.assertEqual([p['last_cost'] for p in listed['products'] if p['id'] == self.product.pk], [120.0])
        img = io.BytesIO()
        Image.new('RGB', (4, 4)).save(img, 'JPEG')
        url = '/api/vendor/purchases/bill/photo/'
        auth = {'HTTP_AUTHORIZATION': f'Bearer {_make_token(self.profile)}'}
        def up(data, key='p1'):
            return self.client.post(url, {'bill_key': key, 'image': SimpleUploadedFile('a.jpg', data)}, **auth)
        with tempfile.TemporaryDirectory() as d, override_settings(MEDIA_ROOT=d):
            self.assertEqual(up(b'not an image').status_code, 400)
            self.assertEqual(up(b'%PDF-1.4').status_code, 400)
            self.assertEqual(up(img.getvalue(), 'none').status_code, 400)
            self.assertEqual(up(img.getvalue()).status_code, 200)
            self.assertEqual(up(img.getvalue()).status_code, 200)
            got = self.client.get(url + '?bill_key=p1', **auth)
            self.assertEqual(b''.join(got.streaming_content), img.getvalue())
            self.assertTrue(self.call('get', '/api/vendor/purchases/bill/?bill_key=p1').json()['bill']['has_photo'])

    def test_supplier_details(self):
        for name, phone in (('Ali', '0300'), ('ali', '0311')):
            self.assertEqual(self.call('post', '/api/vendor/suppliers/', {'name': name, 'phone': phone}).status_code, 200)
        listed = self.call('get', '/api/vendor/purchases/').json()
        self.assertEqual(listed['supplier_info'], [{'name': 'Ali', 'phone': '0311', 'address': ''}])
        self.assertEqual(listed['suppliers'], ['Ali'])

    def test_bill_payment(self):
        self.buy(bill_key='b1', bill_no='77')
        def pay(amount, key):
            return self.call('post', '/api/vendor/purchases/pay/', {'bill_key': 'b1', 'amount': amount, 'request_key': key})
        self.assertEqual((pay('400', 'k1').status_code, pay('400', 'k1').status_code), (200, 200))
        self.assertEqual(pay('700', 'k2').status_code, 400)
        self.assertEqual(self.call('get', '/api/vendor/purchases/').json()['supplier_dues'],
                         [{'supplier': 'Ali', 'due': 600.0}])
        listed = self.call('get', '/api/vendor/purchases/').json()
        bill = listed['bills']['b1']
        self.assertEqual((bill['total'], bill['paid'], listed['purchases'][0]['bill_no']), (1000.0, 400.0, '77'))
        self.call('post', f"/api/vendor/purchases/payments/{bill['last_payment_id']}/cancel/")
        self.assertEqual(self.call('get', '/api/vendor/purchases/').json()['bills']['b1']['paid'], 0.0)

    def test_add_list_cancel_purchase(self):
        key = uuid.uuid4().hex
        first, again = self.buy(request_key=key), self.buy(request_key=key)
        self.assertEqual((first.status_code, again.status_code), (200, 200))
        self.assertEqual(VendorPurchase.objects.count(), 1)
        listed = self.call('get', '/api/vendor/purchases/').json()
        self.assertEqual((listed['purchases'][0]['total'], listed['suppliers']), (1000.0, ['Ali']))
        self.assertIn(self.product.pk, [p['id'] for p in listed['products']])
        pk = listed['purchases'][0]['id']
        done = self.call('post', f'/api/vendor/purchases/{pk}/cancel/')
        self.assertTrue(done.json()['purchase']['cancelled'])

    def test_bad_input_and_other_vendors_product(self):
        theirs = self.item(self.other, 'Burger')
        for kw in ({'qty': '-1'}, {'unit_cost': 'x'}, {'supplier': ''}, {'product': theirs.pk}):
            self.assertEqual(self.buy(**kw).status_code, 400, kw)
        self.assertFalse(VendorPurchase.objects.exists())

    def test_expense_and_profit(self):
        res = self.call('post', '/api/vendor/expenses/', {'category': 'rent', 'amount': '500',
                                                          'request_key': uuid.uuid4().hex})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.call('get', '/api/vendor/expenses/').json()['month_total'], 500.0)
        profit = self.call('get', '/api/vendor/profit/').json()
        self.assertEqual((profit['expenses'], profit['profit']), (500.0, -500.0))
        pk = VendorExpense.objects.get().pk
        self.assertEqual(self.call('post', f'/api/vendor/expenses/{pk}/cancel/').status_code, 200)
        self.assertEqual(self.call('get', '/api/vendor/profit/').json()['expenses'], 0.0)
        self.assertEqual(self.call('get', '/api/vendor/profit/?from=abc').status_code, 400)

    def test_other_vendor_cannot_see_or_cancel(self):
        self.buy()
        pk = VendorPurchase.objects.get().pk
        other = _make_token(self.other)
        self.assertEqual(self.call('get', '/api/vendor/purchases/', token=other).json()['purchases'], [])
        self.assertEqual(self.call('post', f'/api/vendor/purchases/{pk}/cancel/', token=other).status_code, 400)

    def test_no_token_and_staff_blocked(self):
        self.assertEqual(self.client.get('/api/vendor/profit/').status_code, 401)
        user = User.objects.create_user('staff1', password='pw12345!')
        for role in ('manager', 'orders'):
            rec = VendorStaff.objects.create(store=self.profile, user=user, phone='03001112223', role=role)
            token = _make_staff_token(rec)
            for path in ('purchases/', 'expenses/', 'profit/'):
                self.assertEqual(self.call('get', f'/api/vendor/{path}', token=token).status_code, 403, (role, path))
            hidden = self.call('get', '/api/vendor/me/', token=token).json()['hidden']
            self.assertTrue({'vendor_purchases', 'vendor_expenses', 'vendor_profit'} <= set(hidden), role)
            rec.delete()
        owner = self.call('get', '/api/vendor/me/').json()['hidden']
        self.assertFalse({'vendor_purchases', 'vendor_expenses', 'vendor_profit'} & set(owner))

    def test_statement_json_carries_returns(self):
        data = self.call('get', '/api/vendor/statements/?month=' + timezone.localdate().strftime('%Y-%m')).json()
        self.assertEqual(data['statement']['returns'], 0.0)
