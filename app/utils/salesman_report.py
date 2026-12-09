"""Salesman Route Step 7: salesman ki sales aur route visit ka hisaab (report aur target dono yahin se).

Invoice (Sale) ka salesman order se link (koi naya field / migration nahi):
  - challan wala (partial) invoice: SaleItem <- DeliveryChallanItem.sale_item -> challan -> order.salesman
  - baghair challan poora order:    SaleOrder.converted_to_sale -> order.salesman

Salesman ki sales = us ke salesman orders ke invoices
                  + us ke apne banaye invoices jo kisi salesman order ke NAHI.
Is tarah ek invoice na do baar ginta hai, na do salesmen ko jata hai.
"""
from datetime import date

from django.db.models import Q
from django.utils.timezone import localtime

from ..models import Sale, SaleOrder, SaleRetrn
from ..models.trade.routes import RouteStop, RouteVisit, SalesmanCollection, SalesmanCommissionRule
from .commission_rules import pick_rule, summarize


def salesman_sales(users, from_date, to_date):
    """In users (list) ki sales, date range mein. Har Sale sirf ek baar."""
    own_orders = Sale.objects.filter(
        Q(saleitem__challan_items__challan__order__salesman__in=users)
        | Q(converted_from_order__salesman__in=users)).values('pk')
    any_salesman = Sale.objects.filter(
        Q(saleitem__challan_items__challan__order__salesman__isnull=False)
        | Q(converted_from_order__salesman__isnull=False)).values('pk')
    return (Sale.objects
            .filter(Q(pk__in=own_orders) | (Q(created_by__in=users) & ~Q(pk__in=any_salesman)))
            .filter(sale_date__date__gte=from_date, sale_date__date__lte=to_date)
            .prefetch_related('saleitem_set'))


def sales_total(sales):
    """Kul invoice raqam (discount nikaal kar)."""
    return sum(s.total_amount() for s in sales)


def order_counts(users, from_date, to_date):
    """Salesman orders ki ginti: Pending / Approved / Rejected (order banne ki tareekh se)."""
    qs = SaleOrder.objects.filter(order_source='salesman', salesman__in=users,
                                  created_at__date__gte=from_date, created_at__date__lte=to_date)
    return {
        'pending': qs.filter(status='pending').count(),
        'approved': qs.filter(approved_at__isnull=False).exclude(status='cancelled').count(),
        'rejected': qs.filter(status='cancelled').exclude(reject_reason='')
                      .exclude(reject_reason__isnull=True).count(),
    }


def route_stats(users, from_date, to_date):
    """Alag alag dukanen ginta hai (ek dukan ki kai visit = 1), is liye visit % 100 se upar nahi jata.

    GPS (item 8): check-in wali, "dukan par" verified, aur door (flag) wali dukanen.

    Kul = salesman ke active routes ki dukanen + range mein visit hui dukanen
    (jo baad mein route se hata di gayi hon wo bhi).
    """
    stops = set(RouteStop.objects.filter(route__salesman__in=users, route__is_active=True)
                .values_list('customer_id', flat=True))
    visits = RouteVisit.objects.filter(salesman__in=users,
                                       visit_date__gte=from_date, visit_date__lte=to_date)
    visited = set(visits.filter(status__in=('ordered', 'no_order')).values_list('customer_id', flat=True))
    ordered = set(visits.filter(status='ordered').values_list('customer_id', flat=True))
    total = len(stops | visited)
    checked = set(visits.exclude(check_status='').values_list('customer_id', flat=True))
    gps_ok = set(visits.filter(check_status='verified').values_list('customer_id', flat=True))
    gps_far = set(visits.filter(check_status='far').values_list('customer_id', flat=True)) - gps_ok
    return {
        'gps_checked_shops': len(checked),
        'gps_verified_shops': len(gps_ok),
        'gps_far_shops': len(gps_far),
        'route_shops': total,
        'visited_shops': len(visited),
        'ordered_shops': len(ordered),
        'visit_percent': (len(visited) * 100.0 / total) if total else 0,
    }


def collection_stats(users, from_date, to_date):
    """Salesman ki wasooli (item 3): verified / pending / kul (reject nahi gini jati)."""
    from .salesman_collections import collection_totals
    t = collection_totals(users, from_date, to_date)
    return {'collected_verified': t['verified'], 'collected_pending': t['pending'],
            'collected_total': t['verified'] + t['pending']}


def compute_commission(salesman, date_from, date_to):
    """salesman = User ya users ki list. Return {'commission', 'commission_months'}.

    invoice rule: report wali invoice ginti; sale return (return ki tareekh par) usi rate se ghat-ta hai.
    payment rule: sirf Verify hui salesman wasooli.
    """
    users = salesman if isinstance(salesman, (list, tuple)) else [salesman]
    rules = list(SalesmanCommissionRule.objects.filter(is_active=True)
                 .values_list('salesman_id', 'from_date', 'id', 'percent', 'applies_on'))
    entries = []
    for user in users if rules else []:
        def add(basis, rule_day, day, amount):
            rule = pick_rule(rules, user.pk, rule_day)
            if rule and rule[4] == basis:
                entries.append((day, amount, rule[3]))

        for sale in salesman_sales([user], date_from, date_to):
            day = localtime(sale.sale_date).date()
            add('invoice', day, day, sale.total_amount())
        # purane invoice ka return bhi isi range mein ghat-ta hai
        all_sales = salesman_sales([user], date(2000, 1, 1), date_to)
        for ret in (SaleRetrn.objects.filter(sale__in=all_sales.values('pk'),
                                             sale_return_date__date__gte=date_from,
                                             sale_return_date__date__lte=date_to)
                    .select_related('sale')):
            add('invoice', localtime(ret.sale.sale_date).date(),
                localtime(ret.sale_return_date).date(), -ret.total_return_amount())
        for c in SalesmanCollection.objects.filter(salesman=user, status='verified',
                                                   verified_at__date__gte=date_from,
                                                   verified_at__date__lte=date_to):
            day = localtime(c.verified_at).date()
            add('payment', day, day, c.amount)
    total, months = summarize(entries)
    return {'commission': total, 'commission_months': months}
