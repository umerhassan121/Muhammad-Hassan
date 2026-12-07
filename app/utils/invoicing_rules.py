"""Wholesale Step 7: partial invoice ke pure qaide (Django nahi chahiye).

  invoice_bill_no(order_no, existing_count)            INV-<order_no>-1, -2, -3
  advance_for_invoice(advance, already_paid, total)    advance ka kitna hissa is invoice par
  discount_for_invoice(order_discount, order_total, invoice_total, already_discount, is_last)
  fully_invoiced(ordered, invoiced)                    sab items ki poori qty invoice ho gayi?
  reserved_release(reserved_capacity, invoiced_before, invoice_qty)   reserved_stock se kitna kam karna
"""
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal('0.01')
ZERO = Decimal('0.00')
EPS = 1e-6


def _d(v):
    return v if isinstance(v, Decimal) else Decimal(str(v or 0))


def invoice_bill_no(order_no, existing_count):
    """Order ka n-wan invoice: INV-<order_no>-<n>."""
    return f'INV-{order_no}-{int(existing_count) + 1}'


def advance_for_invoice(advance, already_paid, invoice_total):
    """Order ki advance raqam pehle invoice(s) par lagti hai. Jo advance pehle lag chuki us ke baad jo bachi,
    wo is invoice ki raqam tak (usse zyada nahi). Baad ke invoices par 0."""
    left = _d(advance) - _d(already_paid)
    if left <= 0:
        return ZERO
    return min(left, max(_d(invoice_total), ZERO)).quantize(CENT, ROUND_HALF_UP)


def discount_for_invoice(order_discount, order_total, invoice_total, already_discount, is_last):
    """Order ki discount invoices mein hissay ke hisaab se. Aakhri invoice baqi discount le leta hai,
    taake sab invoices ka total order ki discount ke barabar rahe."""
    order_discount, order_total = _d(order_discount), _d(order_total)
    if order_discount <= 0 or order_total <= 0:
        return ZERO
    left = order_discount - _d(already_discount)
    if is_last:
        return max(left, ZERO).quantize(CENT, ROUND_HALF_UP)
    share = (order_discount * _d(invoice_total) / order_total).quantize(CENT, ROUND_HALF_UP)
    return max(min(share, left), ZERO)


def fully_invoiced(ordered, invoiced):
    """ordered / invoiced: {product_id: qty}. True jab har product ki ordered qty invoice ho chuki ho."""
    if not ordered:
        return False
    return all(float(invoiced.get(pid, 0)) + EPS >= float(q) for pid, q in ordered.items())


def reserved_release(reserved_capacity, invoiced_before, invoice_qty):
    """Product ki reserved qty (reserved lines ka jama) mein se is invoice par kitna reserved_stock kam hoga.

    reserved_capacity: reserved lines ki kul qty; invoiced_before: pehle ke invoices ki qty;
    invoice_qty: is invoice ki qty. Jitni qty invoice hui utni hi, par reservation se zyada kabhi nahi."""
    left = float(reserved_capacity) - float(invoiced_before)
    return round(max(min(left, float(invoice_qty)), 0.0), 3)
