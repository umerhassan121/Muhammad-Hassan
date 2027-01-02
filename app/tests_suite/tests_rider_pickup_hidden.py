from app.customer import dispatch
from app.customer.views_rider_portal import _offers_qs
from app.models import DeliveryInfo, SaleOrder
from .tests_pickup_noshow import OrdersBase


class RiderPickupHiddenTests(OrdersBase):
    def ready(self, notes):
        o = self.order(status='ready')
        SaleOrder.objects.filter(pk=o.pk).update(notes=notes)
        o.refresh_from_db()
        return o

    def test_app_and_web_pickup_hidden(self):
        for notes in ('Delivery: pickup', 'x\nDelivery: pickup Rs. 0', 'x\nDelivery: pickup (Rs. 0.00)\ny'):
            o = self.ready(notes)
            self.assertTrue(dispatch.is_pickup(o), notes)
            self.assertNotIn(o.pk, [x.pk for x in _offers_qs()], notes)

    def test_admin_pickup_hidden(self):
        o = self.ready('Delivery: standard')
        DeliveryInfo.objects.update_or_create(sale_order=o, defaults={'delivery_type': 'customer_pickup'})
        self.assertNotIn(o.pk, [x.pk for x in _offers_qs()])

    def test_delivery_order_still_offered(self):
        o = self.ready('Delivery: standard Rs. 100\nDelivery Charge: Rs. 100')
        self.assertFalse(dispatch.is_pickup(o))
        if o.vendor_id:
            self.assertIn(o.pk, [x.pk for x in _offers_qs()])
