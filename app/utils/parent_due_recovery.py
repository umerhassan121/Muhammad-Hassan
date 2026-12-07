"""Parent ka paisa: kitna maal bik chuka hai aur ab child parent ko kitna wapas kar sakta hai.

Sirf hisaab nikalne wala helper (khud kuch post nahi karta; income / expense / profit nahi badalta). Wapsi ka asli
cash transfer income_auto_repay / source_cash mein hota hai.

Rule (principal pehle, profit child ka):
  * Child ne parent ke paise se purchase item kharida  -> ParentDue 'use' row (purchase_item se juri).
  * Us item ka jitna hissa bik gaya (SaleItemBatchUsage, FIFO batch se), utne hissay ki LAGAT parent ko
    wapas banti hai. Us par jo munafa hua woh child ka hai.
  * Sirf wo bika hua hissa gina jata hai jis ka paisa customer se MIL chuka hai. Udhaar par bika hissa
    (customer ne abhi paisa nahi diya) wapsi ke qabil mein tab aata hai jab customer paisa de de.
  * Wapsi ke qabil = min(abhi baqi dena, wasool hua lagat - ab tak ki wapsi), kabhi manfi nahi.
Jin 'use' rows ke saath purchase item nahi (haath se likhi hui) woh "link nahi" mein dikhti hain; unka bika
hua hissa maloom nahi ho sakta, is liye wapsi ke qabil mein shamil nahi.

Pure part (compute_recovery) mein Django import nahi, is liye kahin bhi test ho sakta hai.
"""
from decimal import Decimal, ROUND_HALF_UP

ZERO = Decimal('0')
_CENT = Decimal('0.01')

SOLD_ALL, SOLD_PART, SOLD_NONE = 'all', 'part', 'none'


def _q(v):
    return Decimal(v or 0).quantize(_CENT, rounding=ROUND_HALF_UP)


def compute_recovery(items, balance, repaid_total, untracked_use=ZERO):
    """items: list of dicts, one per purchase item bought with the parent's money:
         {'id','date','product','bought_qty','due_amount','sold_qty','sold_amount','sold_profit'}
       balance      : what the child still owes (use - repay)
       repaid_total : sum of all 'repay' rows of the child
       untracked_use: sum of 'use' rows that are not tied to a purchase item
       -> {'rows': [...], 'recovered_cost','sold_amount','sold_profit','tracked_use','untracked_use',
           'repaid','repayable','stock_cost'}"""
    rows = []
    tot_cost = tot_amt = tot_profit = tot_use = tot_stock = tot_got = ZERO
    for it in items:
        bought = Decimal(str(it['bought_qty'] or 0))
        sold = min(max(Decimal(str(it['sold_qty'] or 0)), ZERO), bought) if bought > 0 else ZERO
        due = Decimal(it['due_amount'] or 0)
        cost = _q(due * sold / bought) if bought > 0 else ZERO
        # part of the sold quantity whose money the customers have really paid (udhaar part is left out)
        recv = Decimal(str(it.get('recv_qty', it['sold_qty']) or 0))
        recv = min(max(recv, ZERO), sold)
        got = _q(due * recv / bought) if bought > 0 else ZERO
        status = SOLD_NONE if sold <= 0 else (SOLD_ALL if sold >= bought else SOLD_PART)
        rows.append({
            'id': it['id'], 'date': it['date'], 'product': it['product'],
            'bought_qty': float(bought), 'sold_qty': float(sold), 'left_qty': float(bought - sold),
            'due_amount': _q(due), 'recovered_cost': cost, 'received_cost': got, 'credit_cost': _q(cost - got),
            'stock_cost': _q(due - cost),
            'sold_amount': _q(it['sold_amount']), 'sold_profit': _q(it['sold_profit']),
            'status': status,
        })
        tot_cost += cost
        tot_got += got
        tot_amt += _q(it['sold_amount'])
        tot_profit += _q(it['sold_profit'])
        tot_use += _q(due)
        tot_stock += _q(due - cost)
    balance = max(Decimal(balance or 0), ZERO)
    repaid = Decimal(repaid_total or 0)
    repayable = max(min(balance, tot_got - repaid), ZERO)
    return {
        'rows': rows, 'recovered_cost': _q(tot_cost), 'received_cost': _q(tot_got), 'credit_cost': _q(tot_cost - tot_got), 'sold_amount': _q(tot_amt), 'sold_profit': _q(tot_profit),
        'tracked_use': _q(tot_use), 'untracked_use': _q(untracked_use), 'repaid': _q(repaid),
        'repayable': _q(repayable), 'stock_cost': _q(tot_stock),
    }


# ----------------------------------------------------------------------------- database part
def _received_share_by_sale(sale_ids):
    """{sale_id: 0..1} = how much of the bill the customer has really paid (Sale.paid / bill after discount).
    Same 'paid' the customers' baqi (udhaar) is worked out from. A bill with no total counts as paid."""
    from django.db.models import Sum
    from app.models import Sale, SaleItem

    out = {}
    if not sale_ids:
        return out
    totals = dict(SaleItem.objects.filter(sale_id__in=sale_ids).order_by().values_list('sale_id')
                  .annotate(t=Sum('total_amt')))
    for sid, disc, paid in Sale.objects.filter(id__in=sale_ids).values_list('id', 'discount_value', 'paid'):
        net = Decimal(totals.get(sid) or 0) - Decimal(disc or 0)
        out[sid] = ZERO if net <= 0 and not paid else (
            Decimal('1') if net <= 0 else min(Decimal('1'), max(ZERO, Decimal(paid or 0) / net)))
    return out


def _sold_by_purchase_item(purchase_item_ids):
    """{purchase_item_id: (sold_qty, sold_amount, sold_profit, received_qty)} from the batches those items created.
    Amount / profit are the batch's own share of every sale line (same rule as the Batch Sale Report).
    received_qty = the sold qty whose money the customer has already paid (udhaar part left out)."""
    from app.models import SaleItemBatchUsage
    from app.utils.batch_report_logic import build_batch_sale_rows

    out = {}
    if not purchase_item_ids:
        return out
    usages = list(SaleItemBatchUsage.objects.filter(batch__purchase_item_id__in=purchase_item_ids)
                  .select_related('sale_item', 'sale_item__sale', 'batch'))
    share = _received_share_by_sale({u.sale_item.sale_id for u in usages})
    for u in usages:
        row = build_batch_sale_rows([u])[0]
        q, a, p, rq = out.get(u.batch.purchase_item_id, (0.0, ZERO, ZERO, 0.0))
        f = float(share.get(u.sale_item.sale_id, Decimal('1')))
        out[u.batch.purchase_item_id] = (q + float(u.qty), a + row.total_amt, p + row.profit, rq + float(u.qty) * f)
    return out


def recovery_for_source(source, balance):
    """Full 'wapsi ke qabil' picture of one CHILD source (DB queries)."""
    from app.models import ParentDue

    dues = list(ParentDue.objects.filter(source=source).select_related('purchase_item', 'purchase_item__product'))
    uses = [d for d in dues if d.kind == 'use' and d.purchase_item_id]
    untracked = sum((d.amount for d in dues if d.kind == 'use' and not d.purchase_item_id), ZERO)
    repaid = sum((d.amount for d in dues if d.kind == 'repay'), ZERO)
    sold = _sold_by_purchase_item([d.purchase_item_id for d in uses])
    items = []
    for d in uses:
        pi = d.purchase_item
        q, a, p, rq = sold.get(pi.pk, (0.0, ZERO, ZERO, 0.0))
        items.append({'id': d.pk, 'date': d.entry_date, 'product': pi.product.name, 'bought_qty': pi.qty,
                      'due_amount': d.amount, 'sold_qty': q, 'sold_amount': a, 'sold_profit': p, 'recv_qty': rq})
    items.sort(key=lambda r: (r['date'], r['id']), reverse=True)
    return compute_recovery(items, balance, repaid, untracked)
