"""product - part of views_customer_portal (split from the old single file; logic unchanged)."""

import logging

from django.shortcuts import render, get_object_or_404
from ...shop_flags import shop_flag
from django.db.models import Sum, Q, Min
from decimal import Decimal
from ...models import Product, CompanyInfo, Inventory, StockBatch, RecentlyViewed

from .delivery import get_delivery_settings
from .helpers import _list_price, _wishlist_ids, enrich_recently_viewed_with_prices, get_cart_count_value

logger = logging.getLogger('app.customer.views_customer_portal')


def product_detail(request, pk):
    """Product detail page"""
    product = get_object_or_404(
        Product.objects.select_related('category', 'brand', 'unit'),
        pk=pk, is_active=True
    )
    
    try:
        RecentlyViewed.track_view(request, product)
        try:                                   # B: shop traffic analytics (never blocks the page)
            from ..shop_traffic import log_product_view
            log_product_view(request, product)
        except Exception:
            logger.exception('shop_traffic product view')
    except Exception as e:
        logger.error(f"Track view error: {e}")
    
    total_stock = Inventory.objects.filter(product=product).aggregate(
        total=Sum('stock')
    )['total'] or 0
    product.available_stock = total_stock
    
    batch = StockBatch.objects.filter(
        product=product,
        remaining_qty__gt=0,
        selling_price__gt=0
    ).order_by('id').first()
    
    if batch:
        base_price = batch.selling_price
        product.has_batch_price = True
    else:
        base_price = _list_price(product)
        product.has_batch_price = False
    
    if product.discount_percentage and product.discount_percentage > 0:
        product.original_price = base_price
        discount_amount = base_price * (product.discount_percentage / Decimal('100'))
        product.price = base_price - discount_amount
        product.discount_amount = discount_amount
        product.has_discount = True
    else:
        product.price = base_price
        product.has_discount = False
        product.original_price = base_price
    
    related = Product.objects.filter(
        Q(category=product.category) | Q(brand=product.brand),
        is_active=True
    ).exclude(id=product.id).select_related('category', 'brand')[:8]
    
    if related:
        related_ids = [p.id for p in related]
        
        related_batch_prices = StockBatch.objects.filter(
            product_id__in=related_ids,
            remaining_qty__gt=0,
            selling_price__gt=0
        ).values('product_id').annotate(
            best_price=Min('selling_price')
        )
        related_price_map = {bp['product_id']: bp['best_price'] for bp in related_batch_prices}
        
        related_stocks = Inventory.objects.filter(
            product_id__in=related_ids
        ).values('product_id').annotate(
            total_stock=Sum('stock')
        )
        related_stock_map = {s['product_id']: s['total_stock'] or 0 for s in related_stocks}
        
        for rp in related:
            if rp.id in related_price_map:
                rp_base_price = related_price_map[rp.id]
                rp.has_batch_price = True
            else:
                rp_base_price = _list_price(rp)
                rp.has_batch_price = False
            
            if rp.discount_percentage and rp.discount_percentage > 0:
                rp.original_price = rp_base_price
                rp_discount = rp_base_price * (rp.discount_percentage / Decimal('100'))
                rp.price = rp_base_price - rp_discount
                rp.has_discount = True
            else:
                rp.price = rp_base_price
                rp.has_discount = False
                rp.original_price = rp_base_price
            
            rp.available_stock = related_stock_map.get(rp.id, 0)
    
    cart = request.session.get('cart', {})
    recently_viewed = RecentlyViewed.get_recently_viewed(request, limit=8)
    recently_viewed = enrich_recently_viewed_with_prices(recently_viewed, cart=cart)
    
    company = CompanyInfo.objects.first()
    delivery_settings = get_delivery_settings()
    
    in_cart_qty = 0
    for item in cart.values():
        try:
            if int(item.get('product_id')) == product.id:
                in_cart_qty += int(item.get('quantity', 0))
        except (ValueError, TypeError):
            pass
    
    from ..item_schedule import describe as schedule_text, unavailable_message as schedule_off
    sched_note = ''
    if product.vendor_id and schedule_off(product):
        sched_note = 'Abhi available nahi' + (f' (sirf {schedule_text(product.schedule)})' if getattr(product, 'schedule', None) else '')
    context = {
        'company_name': company.name if company else 'Shop',
        'company': company,
        'product': product,
        'sched_note': sched_note,
        'in_cart_qty': in_cart_qty,
        'favorites_on': shop_flag('shop_favorites_enabled'),
        'is_wished': product.id in _wishlist_ids(request),
        'option_groups': product.option_groups.filter(is_active=True, parent_option__isnull=True).prefetch_related(
            'options', 'options__child_groups', 'options__child_groups__options'),
        'related_products': related,
        'recently_viewed': recently_viewed,
        'cart_count': get_cart_count_value(request),
        'delivery_settings': delivery_settings,
    }
    return render(request, 'customer_portal/product_detail.html', context)
