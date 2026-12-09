"""Salesman Route Step 5: salesman order ki manzoori.

Run:  python manage.py test app.tests_suite.tests_salesman_approval

NOTE: Django project (settings / manage.py) is zip mein nahi tha, is liye ye tests chalaye nahi gaye.
"""
from django.contrib.auth.models import Group, User
from django.urls import reverse

from app.models import Inventory, Notification, SaleOrder
from app.utils.order_approval import ApprovalError, approve_order, reject_order

from .tests_order_approval import OrderApprovalTests


class SalesmanApprovalTests(OrderApprovalTests):
    """Parent ke setUp / make_order istemal; parent ke tests bhi dobara chalte hain."""

    def setUp(self):
        super().setUp()
        self.sm = User.objects.create_user('ali', password='x')
        self.sm.groups.add(Group.objects.get_or_create(name='Salesman')[0])
        self.admin = User.objects.create_superuser('root', 'r@x.com', 'x')

    def sm_order(self, **kw):
        order = self.make_order(source='salesman', **kw)
        order.salesman = self.sm
        order.save()
        return order

    def test_salesman_approve_notifies_salesman_without_portal_login(self):
        order = self.sm_order()
        approve_order(order, self.user)
        self.assertEqual(order.status, 'confirmed')
        note = Notification.objects.filter(user=self.sm).latest('pk')
        self.assertEqual(note.link, reverse('sm_order_detail', args=[order.pk]))

    def test_salesman_reject_releases_stock(self):
        order = self.sm_order(reserved=True)
        reject_order(order, self.user, 'Rate ghalat')
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(Inventory.objects.get(product=self.p, warehouse=self.wh).reserved_stock, 0)

    def test_salesman_cannot_approve_own_order(self):
        order = self.sm_order()
        self.client.force_login(self.sm)
        r = self.client.post(reverse('sale_order_approve', args=[order.pk]))
        self.assertIn(r.status_code, (302, 403))
        self.assertEqual(SaleOrder.objects.get(pk=order.pk).status, 'pending')

    def test_service_blocks_salesman_approving_or_rejecting_own_order(self):
        # Salesman ke paas permission ho tab bhi apna order khud manzoor / reject nahi ho sakta
        order = self.sm_order()
        with self.assertRaises(ApprovalError):
            approve_order(order, self.sm)
        with self.assertRaises(ApprovalError):
            reject_order(order, self.sm, 'khud reject')
        self.assertEqual(SaleOrder.objects.get(pk=order.pk).status, 'pending')

    def test_manager_can_approve_salesman_order(self):
        order = self.sm_order()
        approve_order(order, self.admin)
        self.assertEqual(SaleOrder.objects.get(pk=order.pk).status, 'confirmed')

    def test_salesman_default_role_has_no_approval_permissions(self):
        from app.security.permission_catalog import ROLE_DEFAULTS
        full = ROLE_DEFAULTS['salesman'][0]
        self.assertNotIn('manage_orders', full)
        self.assertNotIn('approve_salesman_orders', full)
        self.assertIn('take_salesman_orders', full)
        self.assertIn('approve_salesman_orders', ROLE_DEFAULTS['owner'][0])
        self.assertIn('approve_salesman_orders', ROLE_DEFAULTS['manager'][0])

    def test_quick_confirm_and_edit_cannot_skip_approval(self):
        order = self.sm_order()
        self.client.force_login(self.admin)
        self.client.post(reverse('sale_order_quick_status', args=[order.pk, 'confirmed']))
        self.client.post(reverse('sale_order_update', args=[order.pk]), {'status': 'confirmed'})
        self.assertEqual(SaleOrder.objects.get(pk=order.pk).status, 'pending')

    def test_list_filter_and_detail_render(self):
        order = self.sm_order()
        other = self.make_order()
        self.client.force_login(self.admin)
        r = self.client.get(reverse('sale_order_list'), {'source': 'salesman', 'salesman': self.sm.pk})
        self.assertEqual([o.pk for o in r.context['page_obj']], [order.pk])
        self.assertNotIn(other.pk, [o.pk for o in r.context['page_obj']])
        r = self.client.get(reverse('sale_order_detail', args=[order.pk]))
        self.assertContains(r, reverse('sale_order_approve', args=[order.pk]))
