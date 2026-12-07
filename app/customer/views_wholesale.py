"""Wholesale Step 5: chhoti dukan ka wholesale portal (retail shop / cart ko chheray bina).

Pages (urls.py mein 'wholesale/' ke neeche):
  catalog, cart, order place, order bheja gaya page, Mere Wholesale Orders, order detail.
  Step 8: Mera Khata (khata/) aur statement print (khata/statement/). Sirf apna data.

Rules:
  * Sirf login customer jis ka customer_type='wholesale' ho. Baqi (retail customer, staff, anonymous) redirect.
  * Cart session ki alag key 'wh_cart' mein (retail 'cart' se alag).
  * Rate hamesha server par get_wholesale_price se; browser se aaya hua rate kabhi nahi manta.
  * Order: order_source='wholesale_portal', status='pending', vendor=None, payment_method='credit',
    delivery_fee=0. Stock check + credit check transaction.atomic ke andar.
"""
import logging
from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import now
from django.views.decorators.http import require_POST
from datetime import date as datetime_date, timedelta
from django.urls import reverse

from ..models import (CompanyInfo, Customer, Product, SaleOrder, SaleOrderItem, WholesalePrice)
from ..security.decorators import customer_login_required
from ..utils.credit import check_credit
from ..utils.customer_statement import build_statement
from ..utils.default_warehouse import get_default_warehouse
from ..utils.wholesale_pricing import effective_tiers, get_wholesale_price
from . import store_orders

logger = logging.getLogger(__name__)

CART_KEY = 'wh_cart'
MAX_QTY = 1000000
ZERO = Decimal('0.00')


# ------------------------------------------------------------------ access
def wholesale_required(view):
    """Login + customer_type='wholesale'. Retail customer / staff / koi aur: redirect."""
    @customer_login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        profile = getattr(request.user, 'customer_profile', None)
        customer = getattr(profile, 'customer', None)
        if customer is None or not customer.is_wholesale:
            messages.error(request, 'Ye page sirf wholesale customers ke liye hai.')
            return redirect('shop_home')
        request.wh_customer = customer
        return view(request, *args, **kwargs)
    return wrapper


# ------------------------------------------------------------------ helpers
def _get_cart(request):
    return request.session.get(CART_KEY, {})


def _save_cart(request, cart):
    request.session[CART_KEY] = cart
    request.session.modified = True


def _cart_count(request):
    return len(_get_cart(request))


def _base_context(request, **extra):
    company = CompanyInfo.objects.first()
    ctx = {
        'company_name': company.name if company else 'Wholesale',
        'customer': request.wh_customer,
        'wh_cart_count': _cart_count(request),
    }
    ctx.update(extra)
    return ctx


def _orderable_products(customer):
    """Products jin par is customer ke liye koi wholesale rate maujood ho (shop ka apna maal)."""
    tiers = WholesalePrice.objects.filter(is_active=True).filter(
        Q(customer_group__isnull=True) | Q(customer_group_id=customer.group_id))
    return Product.objects.filter(
        is_active=True, approval_status='approved', vendor__isnull=True,
        pk__in=tiers.values('product_id'))


def _parse_qty(raw):
    try:
        qty = round(float(raw), 3)
    except (TypeError, ValueError):
        return None
    if qty != qty or qty <= 0 or qty > MAX_QTY:      # NaN, zero, negative, bohat bara
        return None
    return qty


def _cart_lines(request):
    """Cart ki lines + rate (server se). Return (lines, subtotal, has_problem)."""
    customer = request.wh_customer
    cart = _get_cart(request)
    products = _orderable_products(customer).in_bulk([int(k) for k in cart if str(k).isdigit()])
    lines, subtotal, problem = [], ZERO, False
    for key, item in cart.items():
        product = products.get(int(key)) if str(key).isdigit() else None
        qty = item.get('quantity') or 0
        price = get_wholesale_price(product, customer, qty) if product else None
        line = {'product_id': int(key), 'name': item.get('name', ''), 'product': product,
                'qty': qty, 'price': price, 'total': None, 'error': ''}
        if product is None:
            line['error'] = 'Ye product ab available nahi.'
            problem = True
        elif price is None:
            line['error'] = f'Is qty par rate nahi mila (kam az kam {qty:g} se kam).'
            problem = True
        else:
            line['total'] = (Decimal(str(qty)) * price).quantize(ZERO)
            subtotal += line['total']
        lines.append(line)
    return lines, subtotal, problem


# ------------------------------------------------------------------ catalog
@wholesale_required
def catalog(request):
    customer = request.wh_customer
    q = (request.GET.get('q') or '').strip()[:60]
    qs = _orderable_products(customer).select_related('unit').order_by('name')
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(serial_no__icontains=q) | Q(barcode__icontains=q))
    page = Paginator(qs, 24).get_page(request.GET.get('page', 1))

    ids = [p.pk for p in page]
    by_product = {}
    for t in WholesalePrice.objects.filter(is_active=True, product_id__in=ids).filter(
            Q(customer_group__isnull=True) | Q(customer_group_id=customer.group_id)):
        by_product.setdefault(t.product_id, []).append(t)
    in_cart = _get_cart(request)
    for p in page:
        p.tiers = effective_tiers(by_product.get(p.pk, []), customer.group_id)
        p.cart_qty = (in_cart.get(str(p.pk)) or {}).get('quantity')
    return render(request, 'customer_portal/wholesale/catalog.html',
                  _base_context(request, page_obj=page, q=q))


# ------------------------------------------------------------------ cart
@wholesale_required
@require_POST
def cart_add(request):
    qty = _parse_qty(request.POST.get('qty'))
    pid = request.POST.get('product_id', '')
    if qty is None or not pid.isdigit():
        messages.error(request, 'Sahi qty likhein.')
        return redirect('wh_catalog')
    product = _orderable_products(request.wh_customer).filter(pk=int(pid)).first()
    if product is None:
        messages.error(request, 'Ye product available nahi.')
        return redirect('wh_catalog')
    cart = dict(_get_cart(request))
    line = cart.get(str(product.pk)) or {'product_id': product.pk, 'name': product.name, 'quantity': 0}
    line['quantity'] = min(round(line['quantity'] + qty, 3), MAX_QTY)
    cart[str(product.pk)] = line
    _save_cart(request, cart)
    messages.success(request, f'{product.name} cart mein jod diya.')
    return redirect('wh_catalog')


@wholesale_required
def cart_view(request):
    lines, subtotal, problem = _cart_lines(request)
    customer = request.wh_customer
    credit = None
    if customer.credit_limit and customer.credit_limit > 0:
        used = customer.credit_used()
        credit = {'limit': customer.credit_limit, 'used': used,
                  'available': max(customer.credit_limit - used, ZERO),
                  'over': used + subtotal > customer.credit_limit}
    return render(request, 'customer_portal/wholesale/cart.html',
                  _base_context(request, lines=lines, subtotal=subtotal, problem=problem, credit=credit))


@wholesale_required
@require_POST
def cart_update(request):
    pid = request.POST.get('product_id', '')
    cart = dict(_get_cart(request))
    if pid.isdigit() and pid in cart:
        qty = _parse_qty(request.POST.get('qty'))
        if qty is None:
            cart.pop(pid)                       # 0 / galat qty: line hata do
        else:
            cart[pid] = {**cart[pid], 'quantity': qty}
        _save_cart(request, cart)
    return redirect('wh_cart')


@wholesale_required
@require_POST
def cart_remove(request, product_id):
    cart = dict(_get_cart(request))
    if cart.pop(str(product_id), None) is not None:
        _save_cart(request, cart)
    return redirect('wh_cart')


# ------------------------------------------------------------------ place order
@wholesale_required
@require_POST
def place_order(request):
    cart = _get_cart(request)
    if not cart:
        messages.error(request, 'Cart khali hai.')
        return redirect('wh_catalog')
    warehouse = get_default_warehouse()
    if not warehouse:
        messages.error(request, 'Warehouse nahi mila. Store se rabta karein.')
        return redirect('wh_cart')

    po_number = (request.POST.get('po_number') or '').strip()[:50]
    note = (request.POST.get('note') or '').strip()[:300]

    try:
        with transaction.atomic():
            # Customer row lock: ek hi customer ke do order saath saath credit se na guzar jayen
            customer = Customer.objects.select_for_update().get(pk=request.wh_customer.pk)
            request.wh_customer = customer

            recent = SaleOrder.objects.filter(
                customer=customer, order_source='wholesale_portal', status='pending',
                created_at__gte=now() - timedelta(seconds=30)).first()
            if recent:
                messages.warning(request, f'Aap ka order #{recent.order_no} abhi bheja ja chuka hai.')
                return redirect('wh_my_orders')

            lines, subtotal, problem = _cart_lines(request)
            if problem:
                messages.error(request, 'Cart mein masla hai. Neeche likhi lines theek karein.')
                return redirect('wh_cart')

            stock_error = store_orders.check_and_lock_stock(cart, warehouse)
            if stock_error:
                messages.error(request, stock_error)
                return redirect('wh_cart')

            ok, credit_msg = check_credit(customer, subtotal)
            if not ok:
                messages.error(request, credit_msg)
                return redirect('wh_cart')

            order = SaleOrder.objects.create(
                customer=customer, warehouse=warehouse, order_date=now(), status='pending',
                order_source='wholesale_portal', vendor=None, payment_method='credit',
                delivery_fee=ZERO, customer_po_number=po_number or None,
                delivery_address=(getattr(customer, 'address', '') or ''),
                notes='🏪 WHOLESALE PORTAL ORDER' + (f'\n{note}' if note else ''),
                created_by=request.user)
            for ln in lines:
                SaleOrderItem.objects.create(order=order, product_id=ln['product_id'],
                                             qty=ln['qty'], price=ln['price'])
            from ..utils.order_approval import notify_new_wholesale_order
            transaction.on_commit(lambda: notify_new_wholesale_order(order))
    except Exception:
        logger.exception('wholesale place_order failed (customer %s)', request.wh_customer.pk)
        messages.error(request, 'Order nahi ban saka. Dobara koshish karein.')
        return redirect('wh_cart')

    _save_cart(request, {})
    return redirect('wh_order_sent', order_id=order.pk)


# ------------------------------------------------------------------ orders
def _own_order(request, order_id):
    """Sirf apna wholesale order; warna 404 (dusre ka ID dalne se kuch nahi milta)."""
    return get_object_or_404(SaleOrder.objects.select_related('approved_by'), pk=order_id,
                             customer=request.wh_customer, order_source='wholesale_portal')


@wholesale_required
def order_sent(request, order_id):
    order = _own_order(request, order_id)
    return render(request, 'customer_portal/wholesale/order_sent.html',
                  _base_context(request, order=order, total=order.total_after_discount()))


@wholesale_required
def my_orders(request):
    orders = (SaleOrder.objects.filter(customer=request.wh_customer, order_source='wholesale_portal')
              .prefetch_related('items').order_by('-order_date'))
    page = Paginator(orders, 15).get_page(request.GET.get('page', 1))
    for o in page:
        o.total = o.total_after_discount()
    return render(request, 'customer_portal/wholesale/my_orders.html',
                  _base_context(request, page_obj=page))


@wholesale_required
def order_detail(request, order_id):
    order = _own_order(request, order_id)
    items = list(order.items.select_related('product'))
    return render(request, 'customer_portal/wholesale/order_detail.html',
                  _base_context(request, order=order, items=items, total=order.total_after_discount(),
                                challans=_challan_rows(order, items)))


def _challan_rows(order, items):
    """Step 6: customer ko sirf dispatch ho chuke challans: tareekh, gari no, driver phone, kitna bheja, kitna baqi.

    Baqi har challan ke baad ka hai (order ki kul qty - ab tak ke sab challans ki qty).
    """
    from ..utils.challan_rules import pending_after_each
    total_ordered = sum(i.qty for i in items)
    challans = list(order.challans.select_related('vehicle').prefetch_related('items__product').order_by('id'))
    sent = [sum(ci.qty for ci in c.items.all()) for c in challans]
    left = pending_after_each(total_ordered, sent)
    rows = []
    for c, qty, pending in zip(challans, sent, left):
        if not c.dispatched_at:
            continue                      # abhi tayyar hua, gari rawana nahi hui: customer ko nahi dikhana
        rows.append({
            'challan': c, 'sent': qty, 'pending': pending,
            'items': [(ci.product.name, ci.qty) for ci in c.items.all()],
        })
    return rows


# ------------------------------------------------------------------ Step 8: Mera Khata
def _parse_date(raw):
    try:
        return datetime_date.fromisoformat((raw or '').strip())
    except ValueError:
        return None


@wholesale_required
def my_khata(request):
    """Mera Khata: kul outstanding, credit limit, bachi limit, invoices (baqi + due date), payments.

    Data hamesha request.wh_customer ka (login wala), URL / GET se customer kabhi nahi liya jata."""
    from ..models import CustomerPayment
    customer = request.wh_customer
    st = build_statement(customer)
    limit = customer.credit_limit or ZERO
    payments = (CustomerPayment.objects.filter(customer=customer)
                .select_related('payment_method', 'sale').order_by('-payment_date', '-id')[:50])
    return render(request, 'customer_portal/wholesale/khata.html', _base_context(
        request, st=st, invoices=st['invoices'], payments=payments,
        outstanding=st['outstanding_now'], credit_limit=limit,
        credit_used=customer.credit_used(), credit_available=customer.credit_available(),
        overdue_total=sum((i['balance'] for i in st['invoices'] if i['days_late'] > 0), ZERO)))


@wholesale_required
def my_statement(request):
    """Statement ka print / PDF page (tareekh se tareekh). Sirf apna khata."""
    customer = request.wh_customer
    date_from, date_to = _parse_date(request.GET.get('from')), _parse_date(request.GET.get('to'))
    return render(request, 'orders/customer_statement_print.html', {
        'company': CompanyInfo.objects.first(), 'customer': customer,
        'st': build_statement(customer, date_from, date_to),
        'back_url': reverse('wh_khata'), 'is_portal': True,
    })
