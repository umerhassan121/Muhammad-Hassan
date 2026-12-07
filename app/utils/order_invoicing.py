"""Wholesale Step 7: invoice sirf bheji hui (challan wali) qty ka.

  create_invoice_from_challans(order, challans, user)   un challans ki items se Sale + SaleItem (partial invoice)
  convert_order(order, user)                            order ke sab be-invoice challans ka invoice;
                                                        agar order par koi challan hi nahi to purana tareeqa (poora order)
  invoice_challan(challan, user)                        ek challan ka invoice (order se juda ho to partial, warna purana)

Har partial invoice: bill_no INV-<order_no>-1, -2 ...; price order ki; advance sirf pehle invoice(s) par
(post_sale_cash ke saath), baad ke invoices par paid 0 (udhaar); stock aur reserved_stock sirf utna jitna invoice hua.
Order tab 'invoiced' hota hai jab sab items ki poori qty invoice ho chuki ho, warna 'partially_delivered'.
Retail ka auto_invoice_delivered is file ko istemal nahi karta.
"""
import logging
from decimal import Decimal

from django.db import models, transaction
from django.db.models import F, Sum, Value
from django.db.models.functions import Greatest
from django.utils.timezone import now

from . import invoicing_rules as rules

logger = logging.getLogger(__name__)

ZERO = Decimal('0.00')
INVOICEABLE_STATUSES = ('confirmed', 'processing', 'ready', 'partially_delivered', 'delivered')


class InvoiceError(Exception):
    """Invoice na ban sake: message staff ko dikhane ke liye."""


def order_invoices(order):
    """Is order se bane partial invoices (Sale), purane pehle."""
    from ..models import Sale
    return Sale.objects.filter(customer_id=order.customer_id,
                               bill_no__startswith=f'INV-{order.order_no}-').order_by('id')


def invoiced_qty_by_product(order):
    """{product_id: qty} jo challans invoice ho chuke hain."""
    from ..models import DeliveryChallanItem
    return {r['product_id']: r['t'] or 0
            for r in DeliveryChallanItem.objects.filter(challan__order=order, challan__converted_to_sale=True)
            .values('product_id').annotate(t=Sum('qty'))}


def _ordered_by_product(order):
    out = {}
    for it in order.items.all():
        out[it.product_id] = out.get(it.product_id, 0) + it.qty
    return out


def _lock_order(order):
    from ..models import SaleOrder
    locked = SaleOrder.objects.select_for_update().get(pk=order.pk)
    if locked.status in ('cancelled', 'invoiced') or locked.converted_to_sale_id:
        raise InvoiceError('Ye order pehle hi invoice ho chuka hai ya cancel hai.')
    return locked


def _release_reserved(order, invoice_qty, invoiced_before):
    """Jitni qty invoice hui utna hi reserved_stock kam; jis line ki poori qty invoice ho gayi uska reserved flag band."""
    from ..models import Inventory, SaleOrderItem
    reserved_lines = list(order.items.filter(reserved=True).order_by('id'))
    capacity = {}
    for it in reserved_lines:
        capacity[it.product_id] = capacity.get(it.product_id, 0) + it.qty
    for pid, cap in capacity.items():
        drop = rules.reserved_release(cap, invoiced_before.get(pid, 0), invoice_qty.get(pid, 0))
        if drop > 0:
            Inventory.objects.filter(product_id=pid, warehouse_id=order.warehouse_id).update(
                reserved_stock=Greatest(F('reserved_stock') - drop,
                                        Value(0.0, output_field=models.FloatField())))
        total_invoiced = invoiced_before.get(pid, 0) + invoice_qty.get(pid, 0)
        if total_invoiced + rules.EPS >= cap:
            SaleOrderItem.objects.filter(pk__in=[i.pk for i in reserved_lines if i.product_id == pid]
                                         ).update(reserved=False)


def create_invoice_from_challans(order, challans, user):
    """Challans ki items se ek Sale (partial invoice). Return sale."""
    from ..models import DeliveryChallan, Sale, SaleItem
    from ..customer.vendor_commission import option_sale_item_fields
    from .sale_cash import post_sale_cash

    challan_ids = [c.pk for c in challans]
    if not challan_ids:
        raise InvoiceError('Invoice ke liye koi challan nahi.')
    with transaction.atomic():
        locked = _lock_order(order)
        todo = list(DeliveryChallan.objects.select_for_update().filter(
            pk__in=challan_ids, order=locked, converted_to_sale=False).order_by('id'))
        if len(todo) != len(set(challan_ids)):
            raise InvoiceError('Koi challan is order ka nahi ya pehle hi invoice ho chuka hai.')

        # (product, price) ke hisaab se items jama karo
        groups, invoice_qty = {}, {}
        for ch in todo:
            for ci in ch.items.select_related('product'):
                key = (ci.product_id, ci.price)
                groups[key] = groups.get(key, 0) + ci.qty
                invoice_qty[ci.product_id] = invoice_qty.get(ci.product_id, 0) + ci.qty
        if not groups:
            raise InvoiceError('In challans mein koi item nahi.')

        ordered = _ordered_by_product(locked)
        invoiced_before = invoiced_qty_by_product(locked)
        after = dict(invoiced_before)
        for pid, q in invoice_qty.items():
            after[pid] = after.get(pid, 0) + q
        is_last = rules.fully_invoiced(ordered, after)

        invoice_total = sum((Decimal(str(q)) * price for (pid, price), q in groups.items()), ZERO)
        prior = list(order_invoices(locked))
        order_total = locked.total_amount()
        discount = rules.discount_for_invoice(locked.discount_value, order_total, invoice_total,
                                              sum((s.discount_value for s in prior), ZERO), is_last)
        paid = rules.advance_for_invoice(locked.advance_payment, sum((s.paid for s in prior), ZERO),
                                         invoice_total - discount)

        sale = Sale.objects.create(
            warehouse=locked.warehouse, customer=locked.customer,
            bill_no=rules.invoice_bill_no(locked.order_no, len(prior)),
            sale_date=now(), paid=paid, discount_value=discount, created_by=user)

        line_by_product = {}
        for it in locked.items.select_related('product').order_by('id'):
            line_by_product.setdefault(it.product_id, it)
        for (pid, price), qty in groups.items():
            SaleItem.objects.create(sale=sale, product_id=pid, qty=qty, price=price,
                                    **option_sale_item_fields(line_by_product[pid]))

        # challan items ko un ke invoice ki line se jodo (sirf record ke liye)
        for ch in todo:
            for ci in ch.items.all():
                si = sale.saleitem_set.filter(product_id=ci.product_id, price=ci.price).first()
                if si:
                    ci.sale_item = si
                    ci.save(update_fields=['sale_item'])
        DeliveryChallan.objects.filter(pk__in=[c.pk for c in todo]).update(converted_to_sale=True)

        _release_reserved(locked, invoice_qty, invoiced_before)
        post_sale_cash(sale, paid, user, f"Advance for Sale #{sale.bill_no} - {locked.customer.name}")

        if is_last:
            locked.status = 'invoiced'
            locked.converted_to_sale = sale
            locked.save(update_fields=['status', 'converted_to_sale'])
        elif locked.status != 'partially_delivered':
            locked.status = 'partially_delivered'
            locked.save(update_fields=['status'])
    order.refresh_from_db()
    return sale


def _invoice_whole_order(order, user):
    """Purana tareeqa: order par koi challan hi nahi (counter / staff order). Poora order ek invoice."""
    from ..models import Sale, SaleItem
    from ..customer.vendor_commission import option_sale_item_fields
    from .sale_cash import post_sale_cash

    with transaction.atomic():
        locked = _lock_order(order)
        sale = Sale.objects.create(
            warehouse=locked.warehouse, customer=locked.customer, bill_no=f"INV-{locked.order_no}",
            sale_date=now(), paid=locked.advance_payment, discount_value=locked.discount_value, created_by=user)
        for item in locked.items.select_related('product'):
            SaleItem.objects.create(sale=sale, product=item.product, qty=item.qty, price=item.price,
                                    **option_sale_item_fields(item))
        _release_reserved(locked, {i.product_id: i.qty for i in locked.items.all()}, {})
        post_sale_cash(sale, locked.advance_payment, user,
                       f"Advance for Sale #{sale.bill_no} - {locked.customer.name}")
        locked.status = 'invoiced'
        locked.converted_to_sale = sale
        locked.save(update_fields=['status', 'converted_to_sale'])
    order.refresh_from_db()
    return sale


def convert_order(order, user):
    """Order ka invoice: sab be-invoice challans ka ek invoice; challan na ho to poora order (purana tareeqa)."""
    if order.status not in INVOICEABLE_STATUSES:
        raise InvoiceError('Invoice ke liye order Delivered / Ready honi chahiye.')
    if order.converted_to_sale_id:
        raise InvoiceError('Order pehle hi invoice ho chuka hai.')
    all_challans = list(order.challans.all())
    if not all_challans:
        return _invoice_whole_order(order, user)
    todo = [c for c in all_challans if not c.converted_to_sale]
    if not todo:
        raise InvoiceError('Sab challans pehle hi invoice ho chuke hain. Naya maal bhejne ke liye naya challan banayein.')
    return create_invoice_from_challans(order, todo, user)


def invoice_challan(challan, user):
    """Ek challan ka invoice. Order se juda ho to partial invoice, warna purana simple invoice."""
    if challan.converted_to_sale:
        raise InvoiceError('Ye challan pehle hi invoice ho chuka hai.')
    if challan.order_id:
        return create_invoice_from_challans(challan.order, [challan], user)
    from ..models import DeliveryChallan, Sale, SaleItem
    with transaction.atomic():
        locked = DeliveryChallan.objects.select_for_update().get(pk=challan.pk)
        if locked.converted_to_sale:
            raise InvoiceError('Ye challan pehle hi invoice ho chuka hai.')
        sale = Sale.objects.create(warehouse=locked.warehouse, customer=locked.customer,
                                   bill_no=f"INV-{locked.challan_no}", sale_date=now(), paid=0,
                                   discount_value=0, created_by=user)
        for item in locked.items.all():
            SaleItem.objects.create(sale=sale, product=item.product, qty=item.qty, price=item.price)
        DeliveryChallan.objects.filter(pk=locked.pk).update(converted_to_sale=True)
    challan.refresh_from_db()
    return sale
