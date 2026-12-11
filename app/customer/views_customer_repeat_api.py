"""Repeat orders (web views_repeat jaisa)."""
from django.db import transaction

from ..models import Customer, RepeatOrderPlan, SaleOrder
from . import repeat_plans, store_orders
from .views_customer_api import _data, _err, _s, customer_api
from .views_customer_orders import _ok


@customer_api(['GET', 'POST'])
def api_repeat(request, profile):
    customer = profile.customer
    if request.method == 'POST':
        d = _data(request)
        action = _s(d, 'action', 10)
        ident = str(d.get('id') or '')
        if not ident.isdigit():
            return _err('Invalid id')
        if action == 'create':
            order = SaleOrder.objects.filter(pk=ident, customer=customer).first()
            if order is None:
                return _err('Order not found', 404)
            freq = 'weekly' if _s(d, 'frequency', 10) == 'weekly' else 'daily'
            try:
                day = min(max(int(d.get('weekday') or 0), 0), 6)
                at = repeat_plans.parse_time(_s(d, 'time', 5))
            except (ValueError, TypeError):
                return _err('Invalid time')
            with transaction.atomic():
                Customer.objects.select_for_update().get(pk=customer.pk)
                mine = RepeatOrderPlan.objects.filter(customer=customer, is_active=True)
                if mine.filter(source_order=order).exists():
                    return _err('A repeat already exists for this order', 409)
                if mine.count() >= repeat_plans.MAX_PLANS_PER_CUSTOMER:
                    return _err('Repeat order limit reached', 409)
                names = [i.product.name for i in order.items.select_related('product')[:2]]
                RepeatOrderPlan.objects.create(
                    customer=customer, source_order=order,
                    store_name=(store_orders.store_name(order.vendor_id) if order.vendor_id else '')[:150],
                    summary=', '.join(names)[:250], frequency=freq, weekday=day, time_of_day=at,
                    next_run_at=repeat_plans.compute_next_run(freq, day, at))
        else:
            plan = RepeatOrderPlan.objects.filter(pk=ident, customer=customer).first()
            if plan is None:
                return _err('Plan not found', 404)
            if action == 'delete':
                plan.delete()
            elif action in ('on', 'off'):
                plan.is_active = action == 'on'
                if plan.is_active:
                    plan.next_run_at = repeat_plans.compute_next_run(plan.frequency, plan.weekday, plan.time_of_day)
                plan.save(update_fields=['is_active', 'next_run_at'])
    return _ok({'plans': [
        {'id': p.pk, 'order_id': p.source_order_id, 'title': p.summary or p.store_name,
         'when': repeat_plans.describe(p), 'active': p.is_active}
        for p in RepeatOrderPlan.objects.filter(customer=customer)]})
