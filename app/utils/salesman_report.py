"""Salesman Route Step 7: salesman ki sales aur route visit ka hisaab (report aur target dono yahin se).

Invoice (Sale) ka salesman order se link (koi naya field / migration nahi):
  - challan wala (partial) invoice: SaleItem <- DeliveryChallanItem.sale_item -> challan -> order.salesman
  - baghair challan poora order:    SaleOrder.converted_to_sale -> order.salesman

Salesman ki sales = us ke salesman orders ke invoices
                  + us ke apne banaye invoices jo kisi salesman order ke NAHI.
Is tarah ek invoice na do baar ginta hai, na do salesmen ko jata hai.
"""
from django.db.models import Q

from ..models import Sale, SaleOrder
from ..models.trade.routes import RouteStop, RouteVisit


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
    return {
        'route_shops': total,
        'visited_shops': len(visited),
        'ordered_shops': len(ordered),
        'visit_percent': (len(visited) * 100.0 / total) if total else 0,
    }
