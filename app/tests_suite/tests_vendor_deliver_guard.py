"""
Vendor ka "Mark as delivered": rider assign ho to band (rider hi deliver karega), warna pehle jaisa.

Run:  python manage.py test app.tests_suite.tests_vendor_deliver_guard -v 2
"""
from app.customer import store_orders
from app.models import DeliveryInfo, SaleOrder
from app.tests_suite.tests_vendor_orders import OrdersBase


class VendorDeliveredGuardTests(OrdersBase):
    def assign_rider(self, order, status='assigned'):
        self.rn = getattr(self, 'rn', 0) + 1           # har rider ka alag username / phone
        rider = self.rider(name=f'rdr{self.rn}', phone=f'0300888{self.rn:04d}')
        return DeliveryInfo.objects.create(
            sale_order=order, rider=rider, status=status, delivery_type='local_rider')

    def test_without_rider_vendor_can_still_deliver(self):
        o = self.order(status='ready')
        self.assertIn('delivered', self.lj(tab='active')['orders'][0]['actions'])
        r = self.act(o, 'delivered')
        self.assertEqual(r.status_code, 200, r.content)
        o.refresh_from_db()
        self.assertEqual(o.status, 'invoiced')          # deliver hote hi invoice khud banta hai

    def test_pickup_order_without_rider_vendor_can_deliver(self):
        o = self.order(status='ready')
        DeliveryInfo.objects.create(sale_order=o, delivery_type='customer_pickup', status='pending')
        self.assertEqual(self.act(o, 'delivered').status_code, 200)

    def test_rider_assigned_hides_delivered_action(self):
        o = self.order(status='ready')
        self.assign_rider(o)
        acts = [x for x in self.lj(tab='active')['orders'] if x['id'] == o.pk][0]['actions']
        self.assertNotIn('delivered', acts)

    def test_rider_assigned_vendor_cannot_deliver_via_api(self):
        o = self.order(status='ready')
        self.assign_rider(o)
        r = self.act(o, 'delivered')
        self.assertEqual(r.status_code, 409, r.content)
        o.refresh_from_db()
        self.assertEqual(o.status, 'ready')

    def test_blocked_for_picked_up_and_in_transit_too(self):
        for st in ('picked_up', 'in_transit'):
            o = self.order(status='ready')
            self.assign_rider(o, status=st)
            self.assertEqual(self.act(o, 'delivered').status_code, 409)

    def test_other_vendor_actions_not_affected(self):
        """Rider assign ho to bhi accept / reject / ready ka raasta nahi badla."""
        o = self.order(status='pending')
        self.assign_rider(o)
        self.assertEqual(self.act(o, 'accept').status_code, 200)

    def test_rider_path_still_delivers(self):
        """Rider ka apna raasta (apply_vendor_action seedha) is rok se nahi guzarta."""
        o = self.order(status='ready')
        self.assign_rider(o)
        order = SaleOrder.objects.get(pk=o.pk)
        store_orders.apply_vendor_action(order, 'delivered', user=None)
        order.refresh_from_db()
        self.assertEqual(order.status, 'invoiced')         # deliver hote hi invoice khud banta hai

    def test_unassigned_rider_gives_button_back(self):
        o = self.order(status='ready')
        di = self.assign_rider(o)
        self.assertEqual(self.act(o, 'delivered').status_code, 409)
        DeliveryInfo.objects.filter(pk=di.pk).update(rider=None, status='pending')
        self.assertEqual(self.act(o, 'delivered').status_code, 200)
