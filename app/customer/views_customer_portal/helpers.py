"""helpers - part of views_customer_portal (split from the old single file; logic unchanged)."""

import logging

from django.utils.timezone import now
from django.db.models import Sum, Q, Min, Count, F
from .. import product_offers as vendor_offers, store_orders
from django.core.cache import cache
from decimal import Decimal
from datetime import datetime, timedelta
from types import SimpleNamespace
from ...models import Product, Category, CustomerOTP, Inventory, StockBatch

from .delivery import calculate_delivery_charges, get_delivery_options, get_delivery_settings

logger = logging.getLogger('app.customer.views_customer_portal')


def get_cart_count_value(request):
    cart = request.session.get('cart', {})
    return sum(item.get('quantity', 0) for item in cart.values())


def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')


def get_empty_customer():
    return SimpleNamespace(
        name='',
        email='',
        contact_number='',
        address='',
        customer_code='',
    )


def calculate_cart_data(cart, customer=None, delivery_type='standard'):
    """
    ✅ COMPLETE CART CALCULATION
    with professional delivery system
    """
    cart_items = []
    subtotal = Decimal('0.00')
    
    if not cart:
        return {
            'cart_items': [],
            'subtotal': Decimal('0.00'),
            'delivery_charges': Decimal('0.00'),
            'total_amount': Decimal('0.00'),
            'delivery_info': None,
            'delivery_options': [],
            'free_delivery_progress': None,
            'store': None,
        }
    
    # Calculate items
    product_ids = []
    for item in cart.values():
        pid = item.get('product_id')
        if pid:
            product_ids.append(pid)
    
    products = Product.objects.in_bulk(product_ids) if product_ids else {}
    
    for key, item in cart.items():
        cart_item = {
            'product_id': item.get('product_id'),
            'name': item.get('name'),
            'price': float(item.get('price', 0)),
            'quantity': int(item.get('quantity', 0)),
            'image': item.get('image'),
            'cart_key': key,
            'options_text': item.get('options_text', ''),
            'note': item.get('note', ''),
        }
        
        item_total = Decimal(str(cart_item['price'])) * cart_item['quantity']
        subtotal += item_total
        cart_item['total'] = float(item_total)
        cart_item['subtotal'] = float(item_total)
        cart_item['product_obj'] = products.get(cart_item['product_id'])
        
        cart_items.append(cart_item)
    
    # ✅ Store ke qaide (vendor store: apni delivery fee + minimum order)
    store = store_orders.cart_store_rules(cart, subtotal)

    if store['is_vendor_store']:
        delivery_info = store_orders.vendor_delivery_info(store)
        delivery_charges = delivery_info['charges']
        delivery_options = store_orders.vendor_delivery_options(store)
        free_delivery_progress = None
        total_amount = subtotal + delivery_charges
        return {
            'cart_items': cart_items,
            'subtotal': subtotal,
            'delivery_charges': delivery_charges,
            'total_amount': total_amount,
            'delivery_info': delivery_info,
            'delivery_options': delivery_options,
            'free_delivery_progress': free_delivery_progress,
            'store': store,
        }

    # ✅ Delivery charges
    delivery_info = calculate_delivery_charges(subtotal, customer, delivery_type)
    delivery_charges = delivery_info['charges']
    
    # ✅ All options
    delivery_options = get_delivery_options(subtotal, customer)
    
    # ✅ Free delivery progress
    settings = get_delivery_settings()
    free_delivery_progress = None
    
    if settings['free_enabled'] and subtotal < settings['free_threshold']:
        remaining = settings['free_threshold'] - subtotal
        percent = int((subtotal / settings['free_threshold']) * 100)
        free_delivery_progress = {
            'remaining': remaining,
            'percent': percent,
            'threshold': settings['free_threshold'],
            'unlocked': False,
        }
    elif settings['free_enabled']:
        free_delivery_progress = {
            'remaining': Decimal('0.00'),
            'percent': 100,
            'threshold': settings['free_threshold'],
            'unlocked': True,
        }
    
    total_amount = subtotal + delivery_charges
    
    return {
        'cart_items': cart_items,
        'subtotal': subtotal,
        'delivery_charges': delivery_charges,
        'total_amount': total_amount,
        'delivery_info': delivery_info,
        'delivery_options': delivery_options,
        'free_delivery_progress': free_delivery_progress,
        'store': store,
    }


def check_otp_verified(request):
    order_verified = request.session.get('order_verified', False)
    
    if order_verified:
        verified_at_str = request.session.get('order_verified_at')
        if verified_at_str:
            try:
                verified_at = datetime.fromisoformat(
                    verified_at_str.replace('Z', '+00:00')
                )
                if now() - verified_at > timedelta(minutes=30):
                    order_verified = False
            except Exception:
                order_verified = False
        else:
            order_verified = False
    
    return order_verified


def get_otp_remaining_seconds(request):
    otp_phone = request.session.get('order_otp_phone')
    
    if not otp_phone:
        return 0, None
    
    try:
        latest_otp = CustomerOTP.objects.filter(
            phone=otp_phone,
            purpose='order',
            is_used=False
        ).order_by('-created_at').first()
        
        if latest_otp and latest_otp.expires_at > now():
            delta = latest_otp.expires_at - now()
            remaining = max(0, int(delta.total_seconds()))
            return remaining, latest_otp
        
        return 0, latest_otp
    except Exception as e:
        logger.error(f"OTP remaining calc error: {e}")
        return 0, None


def enrich_recently_viewed_with_prices(recently_viewed, cart=None):
    if not recently_viewed:
        return recently_viewed
    
    rv_product_ids = [p.id for p in recently_viewed]
    
    rv_batch_prices = StockBatch.objects.filter(
        product_id__in=rv_product_ids,
        remaining_qty__gt=0,
        selling_price__gt=0
    ).values('product_id').annotate(
        best_price=Min('selling_price')
    )
    rv_price_map = {bp['product_id']: bp['best_price'] for bp in rv_batch_prices}
    
    rv_stocks = Inventory.objects.filter(
        product_id__in=rv_product_ids
    ).values('product_id').annotate(
        total_stock=Sum('stock')
    )
    rv_stock_map = {s['product_id']: s['total_stock'] or 0 for s in rv_stocks}
    
    cart_product_ids = set()
    cart_quantities = {}
    if cart:
        for key, item in cart.items():
            try:
                pid = int(item.get('product_id'))
                cart_product_ids.add(pid)
                cart_quantities[pid] = item.get('quantity', 0)
            except (ValueError, TypeError):
                pass
    
    for product in recently_viewed:
        if product.id in rv_price_map:
            base_price = rv_price_map[product.id]
            product.has_batch_price = True
        else:
            base_price = _list_price(product)
            product.has_batch_price = False
        
        if product.discount_percentage and product.discount_percentage > 0:
            product.original_price = base_price
            discount_amount = base_price * (product.discount_percentage / Decimal('100'))
            product.price = base_price - discount_amount
            product.has_discount = True
        else:
            product.price = base_price
            product.has_discount = False
            product.original_price = base_price
        
        product.available_stock = rv_stock_map.get(product.id, 0)
        product.in_cart = product.id in cart_product_ids
        product.cart_quantity = cart_quantities.get(product.id, 0)
    
    return recently_viewed


def store_closed_message(product):
    """Vendor ka store abhi band ya item schedule ke bahar ho to message, warna None (shop ki apni products par kabhi nahi)."""
    if not product.vendor_id:
        return None
    vp = getattr(product.vendor, 'portal_profile', None)
    if vp is not None and not vp.is_open_now:
        return f'{vp.business_name} abhi band hai, baad mein order karein.'
    from ..item_schedule import unavailable_message      # item ka schedule (jaise breakfast sirf subah)
    return unavailable_message(product)


def _list_price(product):
    """Discount se PEHLE ka rate, jab koi batch na ho.

    Product.save() discount wale product ka `price` pehle hi ghata kar rakhta hai; us par dobara
    discount lagane se qeemat do dafa kam hoti thi. Is liye `original_price` se shuru karein.
    """
    own = getattr(product, '_offer_real_discount', product.discount_percentage)
    if own and own > 0 and product.original_price and product.original_price > 0:
        return product.original_price
    return product.price


def get_product_final_price(product):
    batch = StockBatch.objects.filter(
        product=product,
        remaining_qty__gt=0,
        selling_price__gt=0
    ).order_by('id').first()
    
    if batch:
        base_price = batch.selling_price
    else:
        base_price = _list_price(product)
    
    # vendor ka chalu offer bhi lagao: max(product ka apna discount, offer). Jama nahi hote.
    discount = product.discount_percentage
    if product.vendor_id and not getattr(product, 'has_offer', False):
        discount = vendor_offers.effective_discount(product)
    if discount and discount > 0:
        discount_amount = base_price * (discount / Decimal('100'))
        return base_price - discount_amount
    return base_price


def _wishlist_ids(request):
    # views_favorites is module ko import karta hai, is liye yahan function ke andar import (circular se bachne ke liye)
    from ..views_favorites import wishlist_product_ids
    return wishlist_product_ids(request)




def _alias_product_ids(text):
    """Admin ne (Traffic Analytics se) jo alias lagaye, un se mile products ki ids (subquery, join nahi)."""
    from app.models import ProductAlias
    return ProductAlias.objects.filter(alias__icontains=text).values('product_id')


_CAT_EMOJI = [
    (('biryani', 'rice', 'chawal', 'pulao'), '🍛'), (('burger',), '🍔'), (('pizza',), '🍕'),
    (('fast food', 'fries', 'sandwich', 'shawarma', 'roll'), '🍟'), (('chicken', 'meat', 'beef', 'mutton', 'gosht'), '🍗'),
    (('fish', 'seafood'), '🐟'), (('egg', 'anda'), '🥚'), (('dairy', 'milk', 'doodh', 'yogurt', 'dahi', 'butter', 'cheese'), '🥛'),
    (('bakery', 'bread', 'cake', 'biscuit', 'cookie', 'rusk'), '🍞'), (('sweet', 'mithai', 'chocolate', 'dessert', 'candy', 'ice cream'), '🍰'),
    (('drink', 'juice', 'beverage', 'cola', 'soda', 'water', 'cold'), '🥤'), (('tea', 'chai', 'coffee'), '☕'),
    (('fruit',), '🍎'), (('vegetable', 'sabzi', 'sabzi'), '🥦'), (('grocery', 'atta', 'flour', 'daal', 'pulses', 'oil', 'ghee', 'spice', 'masala', 'sugar', 'salt'), '🛒'),
    (('snack', 'chips', 'namkeen', 'nimko'), '🥨'), (('frozen',), '🧊'), (('medicine', 'pharmacy', 'health', 'tablet', 'syrup'), '💊'),
    (('baby', 'diaper', 'kids', 'toy'), '🧸'), (('beauty', 'cosmetic', 'makeup', 'skin', 'hair', 'soap', 'shampoo', 'personal'), '💄'),
    (('clean', 'detergent', 'wash', 'household', 'home', 'kitchen'), '🧹'), (('mobile', 'phone', 'electronic', 'charger', 'cable', 'computer', 'laptop'), '📱'),
    (('cloth', 'shirt', 'dress', 'shoe', 'garment', 'fashion', 'wear'), '👕'), (('pet', 'cat food', 'dog'), '🐾'),
    (('stationery', 'book', 'pen', 'paper', 'office'), '✏️'), (('tool', 'hardware', 'paint', 'electric'), '🔧'),
    (('flower', 'garden', 'plant'), '🌸'), (('gift',), '🎁'),
]


def _category_emoji(name):
    n = (name or '').lower()
    for words, emoji in _CAT_EMOJI:
        if any(w in n for w in words):
            return emoji
    return '🛍️'


def _home_categories():
    """Shop home grid: sirf wo categories jin mein kam az kam 1 active product ho (DB change nahi).
    Tarteeb: admin ne jin ko 'Shop order' diya wo pehle (1,2,3...), phir baqi ziyada products wali pehle."""
    cached = cache.get('shop_home_categories')
    if cached is not None:
        return cached
    rows = (Category.objects.filter(products__is_active=True)
            .annotate(n=Count('products', filter=Q(products__is_active=True)))
            .filter(n__gt=0)
            .order_by(F('shop_sort').asc(nulls_last=True), '-n', 'name')
            .only('id', 'name', 'shop_sort', 'image'))
    out = [{'id': c.id, 'name': c.name, 'icon': _category_emoji(c.name), 'tone': (c.id % 8) + 1,
            'image': (c.image.url if c.image else '')} for c in rows]
    cache.set('shop_home_categories', out, 120)
    return out


def _home_masters():
    """Master (bari) categories jin ke andar kam az kam 1 active product ho."""
    cached = cache.get('shop_home_masters')
    if cached is not None:
        return cached
    from ...models import MasterCategory
    rows = (MasterCategory.objects.filter(is_active=True)
            .annotate(n=Count('categories__products', filter=Q(categories__products__is_active=True)))
            .filter(n__gt=0).order_by('sort_order', 'name'))
    out = [{'id': m.id, 'name': m.name, 'icon': m.icon or '🛍️', 'tone': (m.id % 8) + 1, 'n': m.n} for m in rows]
    cache.set('shop_home_masters', out, 120)
    return out


def _home_tiles(master_id=None):
    """Shop home ke tiles: (tiles, selected_master_name).
    Ab sab categories alag-alag aur flat hain (Food & Drinks ke andar sub-categories wali nesting nahi).
    master_id sirf purane links/app ke liye accept hota hai, ignore hota hai. Page kabhi khali nahi (flat list)."""
    return [dict(c, href=f"?category={c['id']}#products-section") for c in _home_categories()], ''


def _price_products(items):
    """Product cards ke liye batch price, discount aur stock lagata hai (related products wali hi logic)."""
    items = list(items)
    if not items:
        return items
    vendor_offers.overlay(items)
    ids = [p.id for p in items]
    best = {bp['product_id']: bp['best_price'] for bp in StockBatch.objects.filter(
        product_id__in=ids, remaining_qty__gt=0, selling_price__gt=0
    ).values('product_id').annotate(best_price=Min('selling_price'))}
    stock = {s['product_id']: s['total_stock'] or 0 for s in Inventory.objects.filter(
        product_id__in=ids).values('product_id').annotate(total_stock=Sum('stock'))}
    for p in items:
        base = best.get(p.id) or _list_price(p)
        if p.discount_percentage and p.discount_percentage > 0:
            p.original_price = base
            p.price = base - base * (p.discount_percentage / Decimal('100'))
            p.has_discount = True
        else:
            p.price = base
            p.original_price = base
            p.has_discount = False
        p.available_stock = stock.get(p.id, 0)
    return items


def _in_wishlist(request, product_id):
    """Favorites mein hai? (login na ho ya koi dikkat ho to False; page kabhi nahi tootta)"""
    try:
        from ..views_customer_tools import wishlist_ids
        return product_id in wishlist_ids(request)
    except Exception:
        return False
