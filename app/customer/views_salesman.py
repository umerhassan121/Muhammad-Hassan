"""Salesman Route Step 4: salesman ke mobile pages (Aaj ka Route, order, 'Order nahi', mere orders).

Pages (urls.py mein 'salesman/' ke neeche), sab par @salesman_required:
  Meri Deliveries + challan print (Step 6),
  Aaj ka Route, route ki sab dukanen (search), dukan ka naya order (cart), cart add/update/remove,
  order bhejna, order bheja gaya page, 'Order nahi', mere orders, order detail.

Rules:
  * Dukan hamesha get_my_shop_or_404() se (route se bahar ki dukan par 404).
  * Cart session ki alag key 'sm_cart_<dukan id>' mein (wh_cart aur retail cart se bilkul alag).
  * Order ka saara hisaab utils/salesman_orders.py mein; yahan sirf pages hain.
  * Rate hamesha server se; browser ka bheja hua rate kabhi nahi manta.
  * Order detail par salesman sirf apne order (salesman=request.user), warna 404.
"""
import json
import logging
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..models import CompanyInfo, DeliveryChallan, SaleOrder, WholesalePrice
from ..models.trade.routes import RouteStop, RouteVisit
from ..security.salesman_access import (
    get_my_shop_or_404, my_shops, salesman_required, today, todays_routes)
from ..utils.salesman_orders import SalesmanOrderError, create_salesman_order, mark_no_order
from ..utils.wholesale_cart import MAX_QTY, orderable_products, parse_qty, price_lines
from ..utils.wholesale_pricing import effective_tiers

logger = logging.getLogger(__name__)

ZERO = Decimal('0.00')
STATUS_BADGE = {            # order status -> (label, css class)
    'pending': ('Pending', 'sm-pending'),
    'cancelled': ('Rejected', 'sm-bad'),
}


# ------------------------------------------------------------------ helpers
def _cart_key(shop):
    return 'sm_cart_%s' % shop.pk


def _get_cart(request, shop):
    return request.session.get(_cart_key(shop), {})


def _save_cart(request, shop, cart):
    request.session[_cart_key(shop)] = cart
    request.session.modified = True


def _ctx(request, **extra):
    company = CompanyInfo.objects.first()
    ctx = {'company_name': company.name if company else 'Salesman',
           'salesman_name': request.user.get_full_name() or request.user.get_username()}
    ctx.update(extra)
    return ctx


def _credit_info(shop, subtotal=ZERO):
    """Dukan ki credit: limit, used, bachi. Hadd 0 ho to 'koi hadd nahi' (limit None)."""
    used = shop.credit_used()
    limit = shop.credit_limit or ZERO
    return {
        'limit': limit if limit > 0 else None,
        'used': used,
        'available': shop.credit_available(),
        'over': bool(limit > 0 and used + subtotal > limit),
    }


def _pick_route(request):
    """Aaj ke routes aur chuna hua route (?route=<id>, warna pehla). Return (routes, route ya None)."""
    routes = list(todays_routes(request.user))
    chosen = None
    raw = request.GET.get('route', '')
    if raw.isdigit():
        chosen = next((r for r in routes if r.pk == int(raw)), None)
    return routes, chosen or (routes[0] if routes else None)


def _route_board(route):
    """Route ki dukanen tarteeb se, aaj ki visit ke status ke sath, aur din ka summary."""
    stops = (RouteStop.objects.filter(route=route, customer__customer_type='wholesale')
             .select_related('customer').order_by('sequence', 'id'))
    visits = {v.customer_id: v for v in
              RouteVisit.objects.filter(visit_date=today(), route=route).select_related('order')}
    rows, next_found = [], False
    counts = {'ordered': 0, 'no_order': 0, 'pending': 0}
    order_total = ZERO
    for stop in stops:
        visit = visits.get(stop.customer_id)
        status = visit.status if visit else 'pending'
        counts[status] = counts.get(status, 0) + 1
        is_next = status == 'pending' and not next_found
        next_found = next_found or is_next
        if visit and visit.order_id and visit.order.status != 'cancelled':
            order_total += visit.order.total_after_discount()
        rows.append({'stop': stop, 'shop': stop.customer, 'visit': visit,
                     'status': status, 'is_next': is_next})
    total = len(rows)
    summary = {'total': total, 'ordered': counts['ordered'], 'no_order': counts['no_order'],
               'pending': counts['pending'], 'done': counts['ordered'] + counts['no_order'],
               'order_total': order_total}
    return rows, summary


def _next_pending_shop(route):
    if route is None:
        return None
    rows, _s = _route_board(route)
    return next((r['shop'] for r in rows if r['is_next']), None)


def _own_order(request, order_id):
    """Sirf apna salesman order; warna 404."""
    return get_object_or_404(
        SaleOrder.objects.select_related('customer', 'route', 'approved_by'),
        pk=order_id, salesman=request.user, order_source='salesman')


def _badge(order):
    if order.status in STATUS_BADGE:
        return STATUS_BADGE[order.status]
    return ('Confirmed', 'sm-ok') if order.status != 'pending' else STATUS_BADGE['pending']


# ------------------------------------------------------------------ Aaj ka Route
@salesman_required
def route_today(request):
    routes, route = _pick_route(request)
    rows, summary = ([], None)
    if route:
        rows, summary = _route_board(route)
    return render(request, 'salesman/route_today.html', _ctx(
        request, routes=routes, route=route, rows=rows, summary=summary, today=today()))


@salesman_required
def shops(request):
    q = (request.GET.get('q') or '').strip()[:60]
    qs = my_shops(request.user)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(shop_name__icontains=q) |
                       Q(contact_number__icontains=q) | Q(customer_code__icontains=q))
    page = Paginator(qs, 20).get_page(request.GET.get('page', 1))
    for s in page:
        s.credit = _credit_info(s)
    return render(request, 'salesman/shops.html', _ctx(request, page_obj=page, q=q))


# ------------------------------------------------------------------ naya order
@salesman_required
def new_order(request, customer_id):
    shop = get_my_shop_or_404(request.user, customer_id)
    q = (request.GET.get('q') or '').strip()[:60]
    qs = orderable_products(shop).select_related('unit').order_by('name')
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(serial_no__icontains=q) | Q(barcode__icontains=q))
    page = Paginator(qs, 20).get_page(request.GET.get('page', 1))

    by_product = {}
    for t in WholesalePrice.objects.filter(is_active=True, product_id__in=[p.pk for p in page]).filter(
            Q(customer_group__isnull=True) | Q(customer_group_id=shop.group_id)):
        by_product.setdefault(t.product_id, []).append(t)
    cart = _get_cart(request, shop)
    for p in page:
        p.tiers = effective_tiers(by_product.get(p.pk, []), shop.group_id)
        p.cart_qty = (cart.get(str(p.pk)) or {}).get('quantity')
        p.tiers_json = json.dumps([[float(t['min_qty']), float(t['price'])] for t in p.tiers])

    lines, subtotal, problem = price_lines(shop, cart)
    return render(request, 'salesman/new_order.html', _ctx(
        request, shop=shop, page_obj=page, q=q, lines=lines, subtotal=subtotal, problem=problem,
        credit=_credit_info(shop, subtotal), cart_count=len(cart)))


@salesman_required
@require_POST
def cart_add(request, customer_id):
    shop = get_my_shop_or_404(request.user, customer_id)
    qty = parse_qty(request.POST.get('qty'))
    pid = request.POST.get('product_id', '')
    if qty is None or not pid.isdigit():
        messages.error(request, 'Sahi qty likhein.')
        return redirect('sm_new_order', customer_id=shop.pk)
    product = orderable_products(shop).filter(pk=int(pid)).first()
    if product is None:
        messages.error(request, 'Ye product available nahi.')
        return redirect('sm_new_order', customer_id=shop.pk)
    cart = dict(_get_cart(request, shop))
    line = cart.get(str(product.pk)) or {'product_id': product.pk, 'name': product.name, 'quantity': 0}
    line['quantity'] = min(round(line['quantity'] + qty, 3), MAX_QTY)
    cart[str(product.pk)] = line
    _save_cart(request, shop, cart)
    messages.success(request, '%s cart mein jod diya.' % product.name)
    return redirect('sm_new_order', customer_id=shop.pk)


@salesman_required
@require_POST
def cart_update(request, customer_id):
    shop = get_my_shop_or_404(request.user, customer_id)
    pid = request.POST.get('product_id', '')
    cart = dict(_get_cart(request, shop))
    if pid.isdigit() and pid in cart:
        qty = parse_qty(request.POST.get('qty'))
        if qty is None:
            cart.pop(pid)                     # 0 / galat qty: line hata do
        else:
            cart[pid] = {**cart[pid], 'quantity': qty}
        _save_cart(request, shop, cart)
    return redirect('sm_new_order', customer_id=shop.pk)


@salesman_required
@require_POST
def cart_remove(request, customer_id, product_id):
    shop = get_my_shop_or_404(request.user, customer_id)
    cart = dict(_get_cart(request, shop))
    if cart.pop(str(product_id), None) is not None:
        _save_cart(request, shop, cart)
    return redirect('sm_new_order', customer_id=shop.pk)


@salesman_required
@require_POST
def place_order(request, customer_id):
    shop = get_my_shop_or_404(request.user, customer_id)
    cart = _get_cart(request, shop)
    if not cart:
        messages.error(request, 'Cart khali hai.')
        return redirect('sm_new_order', customer_id=shop.pk)
    lines = [(item.get('product_id'), item.get('quantity')) for item in cart.values()]
    try:
        order = create_salesman_order(
            request.user, shop, lines,
            po_number=request.POST.get('po_number', ''), note=request.POST.get('note', ''))
    except SalesmanOrderError as exc:
        messages.error(request, str(exc))
        return redirect('sm_new_order', customer_id=shop.pk)
    except Exception:
        logger.exception('salesman place_order failed (salesman %s, shop %s)', request.user.pk, shop.pk)
        messages.error(request, 'Order nahi ban saka. Dobara koshish karein.')
        return redirect('sm_new_order', customer_id=shop.pk)
    _save_cart(request, shop, {})
    if getattr(order, 'is_duplicate', False):
        messages.warning(request, 'Ye order abhi bheja ja chuka hai (#%s).' % order.order_no)
    return redirect('sm_order_sent', order_id=order.pk)


@salesman_required
@require_POST
def no_order(request, customer_id):
    shop = get_my_shop_or_404(request.user, customer_id)
    try:
        mark_no_order(request.user, shop, request.POST.get('note', ''))
        messages.success(request, '%s: Order nahi mila, mark ho gaya.' % (shop.shop_name or shop.name))
    except SalesmanOrderError as exc:
        messages.error(request, str(exc))
    return redirect('sm_route_today')


# ------------------------------------------------------------------ orders
@salesman_required
def order_sent(request, order_id):
    order = _own_order(request, order_id)
    return render(request, 'salesman/order_sent.html', _ctx(
        request, order=order, total=order.total_after_discount(),
        next_shop=_next_pending_shop(order.route)))


@salesman_required
def my_orders(request):
    orders = (SaleOrder.objects.filter(salesman=request.user, order_source='salesman')
              .select_related('customer', 'route').order_by('-order_date', '-id'))
    page = Paginator(orders, 15).get_page(request.GET.get('page', 1))
    for o in page:
        o.total = o.total_after_discount()
        o.badge_label, o.badge_css = _badge(o)
    return render(request, 'salesman/my_orders.html', _ctx(request, page_obj=page))


@salesman_required
def order_detail(request, order_id):
    order = _own_order(request, order_id)
    label, css = _badge(order)
    return render(request, 'salesman/order_detail.html', _ctx(
        request, order=order, items=list(order.items.select_related('product')),
        total=order.total_after_discount(), badge_label=label, badge_css=css))


# ------------------------------------------------------------------ Step 6: Meri Deliveries + challan print
def _my_challans(user):
    """Salesman ko dikhne wale challan: sirf DISPATCH ho chuke, aur jin ka order.salesman wohi ho
    ya dukan uske route mein ho. (manage_orders / view_sales ki zaroorat nahi.)"""
    shop_ids = list(my_shops(user).values_list('pk', flat=True))
    return (DeliveryChallan.objects
            .filter(dispatched_at__isnull=False)
            .filter(Q(order__salesman=user) | Q(customer_id__in=shop_ids))
            .select_related('customer', 'order', 'order__route', 'order__salesman', 'warehouse', 'vehicle')
            .distinct())


@salesman_required
def deliveries(request):
    """Meri Deliveries: dispatch ho chuke challan, naye pehle."""
    challans = _my_challans(request.user).order_by('-dispatched_at', '-id')
    page = Paginator(challans, 15).get_page(request.GET.get('page', 1))
    for c in page:
        c.total_qty_value = sum(i.qty for i in c.items.all())
    return render(request, 'salesman/deliveries.html', _ctx(request, page_obj=page))


@salesman_required
def challan_print(request, challan_id):
    """Salesman apni dukan ka dispatch challan print kare (wohi challan_print.html). Doosre ka / dispatch na hua: 404."""
    from ..views_frontend.pos_sales.sales import challan_print_context, parse_copies
    challan = get_object_or_404(
        _my_challans(request.user).prefetch_related('items__product'), pk=challan_id)
    return render(request, 'orders/challan_print.html', challan_print_context(
        challan, reverse('sm_deliveries'), back_label='Meri Deliveries',
        copies=parse_copies(request), print_url=reverse('sm_challan_print', args=[challan.pk])))
