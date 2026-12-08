"""Wholesale cart ka hisaab: wholesale portal aur salesman order dono yahi use karte hain.

parse_qty pure hai (Django nahi chahiye); baqi functions Django import andar karte hain.
"""
from decimal import Decimal

from .wholesale_pricing import get_wholesale_price

MAX_QTY = 1000000
ZERO = Decimal('0.00')


def parse_qty(raw):
    try:
        qty = round(float(raw), 3)
    except (TypeError, ValueError):
        return None
    if qty != qty or qty <= 0 or qty > MAX_QTY:      # NaN, zero, negative, bohat bara
        return None
    return qty


def orderable_products(customer):
    """Products jin par is customer ke liye koi wholesale rate maujood ho (shop ka apna maal)."""
    from django.db.models import Q
    from ..models import Product, WholesalePrice
    tiers = WholesalePrice.objects.filter(is_active=True).filter(
        Q(customer_group__isnull=True) | Q(customer_group_id=customer.group_id))
    return Product.objects.filter(
        is_active=True, approval_status='approved', vendor__isnull=True,
        pk__in=tiers.values('product_id'))


def price_lines(customer, cart):
    """Cart ki lines + rate (server se). Return (lines, subtotal, has_problem)."""
    products = orderable_products(customer).in_bulk([int(k) for k in cart if str(k).isdigit()])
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
