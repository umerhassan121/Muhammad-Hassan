"""Wholesale Step 8: baqi invoices aur overdue (due date guzar chuki) ka hisab.

  open_invoices(customer=None)                 har invoice ka baqi: items - discount - paid - us invoice ke returns
  overdue_invoices(today, customer=None)       sirf wo jin ki due_date guzar chuki (kitne din late ke saath)
  group_by_customer(rows)                      customer-wise total, sab se zyada late pehle
  payment_reminder_text(...)                   WhatsApp reminder ka matn
"""
from collections import OrderedDict
from decimal import Decimal

from django.db.models import Sum
from django.utils.timezone import localdate

from . import due_rules

ZERO = Decimal('0.00')


def open_invoices(customer=None, customer_ids=None):
    """Wo invoices (Sale) jin ka kuch baqi hai. List of dict, purani pehle."""
    from ..models import Sale, SaleItem, SaleRetrn

    sales = Sale.objects.select_related('customer')
    if customer is not None:
        sales = sales.filter(customer=customer)
    if customer_ids is not None:
        sales = sales.filter(customer_id__in=customer_ids)
    sales = list(sales.order_by('sale_date', 'id'))
    ids = [s.pk for s in sales]
    if not ids:
        return []
    items = {r['sale_id']: r['t'] or ZERO for r in
             SaleItem.objects.filter(sale_id__in=ids).values('sale_id').annotate(t=Sum('total_amt'))}
    returned = {r['sale_id']: r['t'] or ZERO for r in
                SaleRetrn.objects.filter(sale_id__in=ids).values('sale_id')
                .annotate(t=Sum('return_items__total_amt'))}
    rows = []
    for s in sales:
        total = items.get(s.pk, ZERO) - (s.discount_value or ZERO)
        balance = total - (s.paid or ZERO) - returned.get(s.pk, ZERO)
        if balance <= 0:
            continue
        rows.append({'sale': s, 'customer': s.customer, 'bill_no': s.bill_no, 'sale_date': s.sale_date,
                     'due_date': s.due_date, 'total': total, 'paid': s.paid or ZERO, 'balance': balance})
    return rows


def overdue_invoices(today=None, customer=None, customer_ids=None):
    """Baqi invoices jin ki due_date guzar chuki. 'days_late' har row mein; sab se zyada late pehle."""
    today = today or localdate()
    out = []
    for r in open_invoices(customer, customer_ids):
        late = due_rules.days_late(r['due_date'], today)
        if late > 0:
            out.append({**r, 'days_late': late})
    out.sort(key=lambda r: (-r['days_late'], r['sale_date']))
    return out


def group_by_customer(rows):
    """[{'customer', 'invoices': [...], 'total', 'max_late'}] sab se zyada late customer pehle."""
    groups = OrderedDict()
    for r in rows:
        g = groups.setdefault(r['customer'].pk, {'customer': r['customer'], 'invoices': [],
                                                 'total': ZERO, 'max_late': 0})
        g['invoices'].append(r)
        g['total'] += r['balance']
        g['max_late'] = max(g['max_late'], r.get('days_late', 0))
    return sorted(groups.values(), key=lambda g: (-g['max_late'], -g['total']))


def payment_reminder_text(customer_name, invoices, total, company=''):
    """Overdue reminder ka matn (invoices: [{'bill_no', 'balance', 'due_date', 'days_late'}])."""
    lines = [f"Assalam o Alaikum {customer_name},",
             f"Ye yaad dehani hai ke neeche likhe invoices ki ada'egi ka waqt guzar chuka hai:"]
    for i in invoices[:10]:
        due = i['due_date'].strftime('%d-%m-%Y') if i.get('due_date') else '-'
        lines.append(f"- {i['bill_no']}: Rs {i['balance']:,.2f} (due {due}, {i['days_late']} din late)")
    if len(invoices) > 10:
        lines.append(f"... aur {len(invoices) - 10} invoices")
    lines.append(f"Kul baqi (overdue): Rs {total:,.2f}")
    lines.append("Meharbani karke jald ada'egi farma dein. Shukriya.")
    if company:
        lines.append(f"- {company}")
    return "\n".join(lines)
