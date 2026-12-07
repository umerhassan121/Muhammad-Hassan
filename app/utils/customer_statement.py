"""Wholesale Step 8: customer ka khata (statement) kisi bhi tareekh ke darmiyan.

build_statement(customer, date_from=None, date_to=None) -> dict
  opening      date_from se pehle ka baqi
  lines        har line: date, kind (invoice / advance / payment / return), ref, text, debit, credit, balance
  total_debit, total_credit, closing
  invoices     abhi ke baqi invoices (due_date, baqi raqam ke saath)

Debit = invoice ka total (items - discount). Credit = bill par pehle se di hui raqam (advance), customer ki
payments (CustomerPayment) aur sale returns. Sale.paid mein advance aur baad ki payments dono jama hoti hain,
is liye advance = paid - us invoice ki payments (FIFO se baante gaye payments purane invoices se pehle).
"""
from decimal import Decimal

from django.db.models import Sum
from django.utils.timezone import localdate, localtime

from . import due_rules
from .overdue import open_invoices

ZERO = Decimal('0.00')


def _local_date(dt):
    try:
        return localtime(dt).date()
    except (ValueError, TypeError, AttributeError):
        return dt.date() if hasattr(dt, 'date') else dt


def build_statement(customer, date_from=None, date_to=None):
    from ..models import CustomerPayment, Sale, SaleItem, SaleRetrn

    sales = list(Sale.objects.filter(customer=customer).order_by('sale_date', 'id'))
    ids = [s.pk for s in sales]
    items = {r['sale_id']: r['t'] or ZERO for r in
             SaleItem.objects.filter(sale_id__in=ids).values('sale_id').annotate(t=Sum('total_amt'))}
    payments = list(CustomerPayment.objects.filter(customer=customer).select_related('payment_method', 'sale')
                    .order_by('payment_date', 'id'))

    direct, unattributed = {}, ZERO
    for p in payments:
        if p.sale_id:
            direct[p.sale_id] = direct.get(p.sale_id, ZERO) + p.amount
        else:
            unattributed += p.amount
    advance = due_rules.split_paid_at_billing([(s.pk, s.paid or ZERO) for s in sales], direct, unattributed)

    events = []
    for s in sales:
        d = _local_date(s.sale_date)
        total = items.get(s.pk, ZERO) - (s.discount_value or ZERO)
        events.append({'date': d, 'order': 0, 'kind': 'invoice', 'ref': s.bill_no,
                       'text': 'Invoice' + (f' (due {s.due_date:%d-%m-%Y})' if s.due_date else ''),
                       'debit': total, 'credit': ZERO})
        if advance.get(s.pk, ZERO) > 0:
            events.append({'date': d, 'order': 1, 'kind': 'advance', 'ref': s.bill_no,
                           'text': 'Bill par ada shuda raqam (advance)', 'debit': ZERO,
                           'credit': advance[s.pk]})
    for p in payments:
        method = p.payment_method.name if p.payment_method_id else ''
        ref = p.reference_no or (p.sale.bill_no if p.sale_id else '')
        events.append({'date': _local_date(p.payment_date), 'order': 2, 'kind': 'payment', 'ref': ref,
                       'text': ('Payment ' + method).strip(), 'debit': ZERO, 'credit': p.amount})
    for r in SaleRetrn.objects.filter(customer=customer).annotate(t=Sum('return_items__total_amt')):
        if r.t:
            events.append({'date': _local_date(r.sale_return_date), 'order': 3, 'kind': 'return',
                           'ref': r.bill_no, 'text': 'Sale return', 'debit': ZERO, 'credit': r.t})

    result = due_rules.build_statement_lines(events, date_from, date_to)
    today = localdate()
    inv = open_invoices(customer)
    for r in inv:
        r['days_late'] = due_rules.days_late(r['due_date'], today)
    result['invoices'] = inv
    result['outstanding_now'] = sum((r['balance'] for r in inv), ZERO)
    result['date_from'], result['date_to'] = date_from, date_to
    return result
