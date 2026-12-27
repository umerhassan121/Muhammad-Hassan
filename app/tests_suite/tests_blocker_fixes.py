"""Blocker fixes: daftar ke pages bahar walon se band; vendor Help / Support / Reports khulte hain."""
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from app.models import (Customer, CustomerProfile, Product, RiderProfile, SaleOrder, SaleOrderItem, SupportTicket,
                        Vendor, VendorProfile, VendorStaff, Warehouse)



class Base(TestCase):
    def setUp(self):
        # test ke login mein IP nahi hoti (alag masla: login record); yahan woh record band
        patcher = mock.patch('app.security.signals_security.track_login_attempt')
        patcher.start()
        self.addCleanup(patcher.stop)


OFFICE = ['/', '/operations/checklist/', '/settings/voice-announcement/', '/notifications/', '/profile/']


class OfficeAccessTests(Base):
    def setUp(self):
        super().setUp()
        vendor = Vendor.objects.create(name='Shop A', vendor_code='A1')
        self.owner = User.objects.create_user('owner', password='x')
        self.profile = VendorProfile.objects.create(vendor=vendor, user=self.owner, business_name='Shop A',
                                                    is_approved=False)
        self.staff = User.objects.create_user('vstaff', password='x')
        VendorStaff.objects.create(store=self.profile, user=self.staff, name='S', phone='03001111111')
        self.rider = User.objects.create_user('rider', password='x')
        RiderProfile.objects.create(user=self.rider, name='R', phone='03002222222')
        self.buyer = User.objects.create_user('buyer', password='x')
        CustomerProfile.objects.create(customer=Customer.objects.create(name='B', customer_code='B1'), user=self.buyer)

    def test_outsiders_never_get_an_office_page(self):
        for user in (self.owner, self.staff, self.rider, self.buyer):
            self.client.force_login(user)
            for url in OFFICE:
                r = self.client.get(url)
                self.assertEqual(r.status_code, 302, f'{user} {url}')
                self.assertTrue(r.url.startswith('/shop/'), f'{user} {url} -> {r.url}')

    def test_outsider_cannot_use_office_chatbot(self):
        self.client.force_login(self.owner)
        r = self.client.post('/api/chatbot/', '{"question": "total profit"}', content_type='application/json')
        self.assertEqual(r.status_code, 403)

    def test_office_accounts_still_work(self):
        boss = User.objects.create_superuser('boss', 'b@x.com', 'x')
        plain = User.objects.create_user('plain', password='x')            # daftar ka, bina role
        self.owner.groups.add(Group.objects.create(name='Sales Staff'))     # vendor jise daftar ne role diya
        for user in (boss, plain, self.owner):
            self.client.force_login(user)
            self.assertEqual(self.client.get('/').status_code, 200, user.username)

    def test_outsider_can_logout(self):
        self.client.force_login(self.owner)
        self.client.get('/logout/')
        self.assertNotIn('_auth_user_id', self.client.session)


class VendorPagesTests(Base):
    def setUp(self):
        super().setUp()
        self.vendor = Vendor.objects.create(name='Shop B', vendor_code='B2')
        self.user = User.objects.create_user('v2', password='x')
        self.profile = VendorProfile.objects.create(vendor=self.vendor, user=self.user, business_name='Shop B',
                                                    is_approved=True)
        self.client.force_login(self.user)

    def test_help_and_support_open(self):
        SupportTicket.objects.create(profile=self.profile, subject='s', vendor_unread=True)
        r = self.client.get(reverse('vendor_help'))
        self.assertContains(r, '1 new')
        r = self.client.get(reverse('vendor_support'))
        self.assertContains(r, 'Payments / payouts')

    def test_reports_totals(self):
        customer = Customer.objects.create(name='C', customer_code='C9')
        product = Product.objects.create(name='Item', vendor=self.vendor, price=Decimal('50'))
        order = SaleOrder.objects.create(customer=customer, vendor=self.vendor, status='delivered',
                                         warehouse=Warehouse.objects.create(name='W'), created_by=self.user)
        SaleOrderItem.objects.create(order=order, product=product, qty=3, price=Decimal('50'))
        SaleOrderItem.objects.create(order=order, product=product, qty=2, price=Decimal('40'), options_key='x')
        for extra in ('', '?top=revenue'):
            r = self.client.get(reverse('vendor_reports') + extra)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(Decimal(r.context['top'][0]['revenue']), Decimal('230'))
            self.assertEqual(r.context['top'][0]['qty'], 5)
        self.assertEqual(self.client.get(reverse('vendor_reports') + '?export=csv').status_code, 200)
