"""home - part of views_customer_portal (split from the old single file; logic unchanged)."""

import logging

from django.shortcuts import render
from ...shop_flags import shop_flag
from django.db.models import Sum, Q, Min, Value, DecimalField
from django.db.models.functions import Coalesce
from django.core.cache import cache
from decimal import Decimal
from ...models import (
    Product, Category, Brand, CompanyInfo, SaleOrder, StockBatch, RecentlyViewed, LiveVisitor,
    DeliveryArea,
)
from ..voice_terms import q_any

from .delivery import get_delivery_area, get_delivery_settings
from .search import find_typo_correction
from .helpers import enrich_recently_viewed_with_prices, get_cart_count_value

logger = logging.getLogger('app.customer.views_customer_portal')


def _home_reco(request, search, category_id, brand_id):
    """Personal recommendations: sirf bina search / filter wale pehle page par (ghalti par khali)."""
    if search or category_id or brand_id or request.GET.get('page', '1') not in ('', '1'):
        return None
    try:
        from ..recommendations import home_rows
        rows = home_rows(request)
        return rows if (rows['reorder'] or rows['favourites'] or rows['trending']) else None
    except Exception as exc:
        logger.error(f"Home recommendations error: {exc}")
        return None


def _home_reorder(request, search, category_id, brand_id):
    """Home ke top par one-click Reorder widget: sirf bina search / filter wale pehle page par."""
    if search or category_id or brand_id or request.GET.get('page', '1') not in ('', '1'):
        return []
    from ..recommendations import home_reorder
    return home_reorder(request)


def _home_nav(request, search, category_id, brand_id, delivery_settings, featured_stores=()):
    """
    Home ke top ki rehnumai (Talabat jaisi): store-type tabs, Delivery/Pickup switch,
    aur chalte order ki Track strip. Koi hissa kharab ho to sirf wahi khali; home nahi tootta.
    """
    nav = {'store_types': [], 'active_order': None, 'mode': 'delivery', 'pickup_enabled': False, 'rows': [], 'cuisines': []}
    if search or category_id or brand_id or request.GET.get('page', '1') not in ('', '1'):
        return nav
    # 1) Delivery / Pickup (session['delivery_type'] wahi hai jo checkout padhta hai)
    try:
        nav['pickup_enabled'] = bool(delivery_settings.get('pickup_enabled'))
        if nav['pickup_enabled'] and request.session.get('delivery_type') == 'pickup':
            nav['mode'] = 'pickup'
    except Exception as exc:
        logger.error('Shop home mode error: %s', exc)
    # 2) Store-type tabs (Restaurants, Grocery...) - sirf wo jin mein live stores hon
    try:
        if shop_flag('shop_stores_enabled'):
            from django.db.models import Count
            from ...models import StoreCategory, VendorProfile
            live_vendors = Product.objects.filter(
                is_active=True, approval_status='approved', vendor__isnull=False
            ).values('vendor')
            counts = dict(
                VendorProfile.objects.filter(is_approved=True, vendor__in=live_vendors)
                .exclude(store_category__isnull=True).values('store_category')
                .annotate(n=Count('id')).values_list('store_category', 'n')
            )
            types = [t for t in StoreCategory.objects.filter(is_active=True) if counts.get(t.id)]
            for t in types:
                t.store_count = counts[t.id]
            nav['store_types'] = types
    except Exception as exc:
        logger.error('Shop home store types error: %s', exc)
    # 3b) Cuisine icons (Pizza, Burger, Biryani...) - sirf jin mein live stores hon
    try:
        if shop_flag('shop_stores_enabled') and shop_flag('shop_cuisines_enabled'):
            from django.db.models import Count
            from ...models import Cuisine, VendorProfile
            live_vendors = Product.objects.filter(
                is_active=True, approval_status='approved', vendor__isnull=False
            ).values('vendor')
            base = VendorProfile.objects.filter(is_approved=True, vendor__in=live_vendors).values('pk')
            nav['cuisines'] = list(
                Cuisine.objects.filter(is_active=True, stores__in=base)
                .annotate(store_count=Count('stores', distinct=True))[:12]
            )
    except Exception as exc:
        logger.error('Shop home cuisines error: %s', exc)
    # 3) Chalta order (pichhle 3 din ka sab se naya) -> Track strip
    try:
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and hasattr(user, 'customer_profile'):
            from datetime import timedelta
            from django.utils import timezone
            customer = user.customer_profile.customer
            o = (SaleOrder.objects.filter(
                    customer=customer,
                    status__in=['pending', 'confirmed', 'processing', 'ready', 'partially_delivered'],
                    order_date__gte=timezone.now() - timedelta(days=3))
                 .order_by('-order_date').first())
            if o:
                label = {
                    'pending': 'Waiting for the store to accept',
                    'confirmed': 'Order confirmed',
                    'processing': 'Being prepared',
                    'ready': 'Ready - on its way',
                    'partially_delivered': 'Partly delivered',
                }.get(o.status, 'In progress')
                if getattr(o, 'big_vehicle_state', '') == 'proposed':
                    label = 'Big vehicle fare needs your approval'
                nav['active_order'] = {'id': o.pk, 'no': o.order_no, 'label': label}
    except Exception as exc:
        logger.error('Shop home active order error: %s', exc)
    # 4) Talabat jaisi rows: Top rated / Fastest / New on the app (featured stores se; kam se kam 2 stores ho tabhi)
    try:
        from datetime import timedelta
        from django.utils import timezone
        live = [st for st in featured_stores if getattr(st, 'status', 'open') != 'closed']
        top = sorted([st for st in live if (st.rating_avg or 0) >= 4 and st.rating_count],
                     key=lambda st: (-(st.rating_avg or 0), -st.rating_count))[:8]
        fast = sorted(live, key=lambda st: (st.eff_time_min, st.eff_time_max))[:8]
        cutoff = timezone.now() - timedelta(days=30)
        new = sorted([st for st in live if st.created_at and st.created_at >= cutoff],
                     key=lambda st: st.created_at, reverse=True)[:8]
        for title, icon, qs, items in (
            ('Top rated', 'bi-star-fill', '?sort=rating', top),
            ('Fastest delivery', 'bi-lightning-charge-fill', '?sort=fastest', fast),
            ('New on the app', 'bi-stars', '', new),
        ):
            if len(items) >= 2:
                nav['rows'].append({'title': title, 'icon': icon, 'qs': qs, 'stores': items})
    except Exception as exc:
        logger.error('Shop home store rows error: %s', exc)
    return nav


def _club_cards():
    """Homepage par Pro aur Loyalty ke cards. Flag band ho to khali; ghalti homepage nahi rokti."""
    cards = []
    try:
        from .. import offers
        pro = offers.pro_settings()
        if pro['enabled']:
            if pro['price'] > 0:
                sub = f"Rs {pro['price']:,.0f} for {pro['days']} days"
            else:
                sub = f"Join for {pro['days']} days"
            if pro['min_order'] > 0:
                sub += f" - on orders over Rs {pro['min_order']:,.0f}"
            cards.append({'css': 'promo-d', 'title': 'Pro: free delivery', 'text': sub,
                          'cta': 'Join Pro', 'url': 'pro_page', 'icon': 'bi-star-fill'})
        loy = offers.loyalty_settings()
        if loy['enabled'] and offers.wallet_enabled() and loy['per_100'] > 0:
            earn = f"{loy['per_100']:g}"
            cards.append({'css': 'promo-e', 'title': 'Earn reward points',
                          'text': f"{earn} point for every Rs 100 you spend; 1 point = Rs {loy['value']:g}",
                          'cta': 'My points', 'url': 'wallet_page', 'icon': 'bi-gift-fill'})
    except Exception as exc:
        logger.error('Shop home club cards error: %s', exc)
    return cards


def shop_home(request):
    """Shop home page"""
    from django.core.paginator import Paginator
    
    products = Product.objects.filter(
        is_active=True
    ).select_related(
        'category', 'brand', 'unit'
    ).only(
        'id', 'name', 'price', 'discount_percentage', 'original_price',
        'image', 'serial_no', 'barcode', 'description',
        'category__name', 'brand__name', 'unit__name'
    )
    
    search = request.GET.get('search', '').strip()[:100] if shop_flag('shop_search_enabled') else ''
    original_search = search
    typo_corrected = None
    
    if search:
        products = products.filter(      # Urdu / Roman Urdu / English (voice_terms)
            q_any(['name', 'serial_no', 'barcode', 'description', 'category__name', 'brand__name'], search)
        )
        
        if not products.exists() and len(search) >= 3:
            corrected, original = find_typo_correction(search)
            
            if corrected != search.lower() and original:
                products = Product.objects.filter(
                    is_active=True
                ).select_related(
                    'category', 'brand', 'unit'
                ).only(
                    'id', 'name', 'price', 'discount_percentage', 'original_price',
                    'image', 'serial_no', 'barcode', 'description',
                    'category__name', 'brand__name', 'unit__name'
                ).filter(
                    Q(name__icontains=corrected) |
                    Q(serial_no__icontains=corrected) |
                    Q(barcode__icontains=corrected) |
                    Q(description__icontains=corrected) |
                    Q(category__name__icontains=corrected) |
                    Q(brand__name__icontains=corrected)
                )
                typo_corrected = corrected
                logger.info(f"🔍 Typo correction: '{search}' → '{corrected}'")
    
    category_id = request.GET.get('category', '')
    if category_id:
        try:
            category_id = int(category_id)
            products = products.filter(category_id=category_id)
        except (ValueError, TypeError):
            category_id = ''
    
    brand_id = request.GET.get('brand', '')
    if brand_id:
        try:
            brand_id = int(brand_id)
            products = products.filter(brand_id=brand_id)
        except (ValueError, TypeError):
            brand_id = ''
    
    from ..stock_alerts import hide_sold_out
    products = hide_sold_out(products)       # jin vendors ne sold-out maal chhupaya hai

    products = products.annotate(
        total_stock=Coalesce(
            Sum('inventory__stock'),
            Value(0.0),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        )
    )
    
    sort = request.GET.get('sort', 'newest')
    if sort == 'price_low':
        products = products.order_by('price')
    elif sort == 'price_high':
        products = products.order_by('-price')
    elif sort == 'name':
        products = products.order_by('name')
    else:
        products = products.order_by('-id')
    
    paginator = Paginator(products, 24)
    page = request.GET.get('page', 1)
    page_obj = paginator.get_page(page)
    
    # New In: sirf saade home page par (search / category / brand filter na ho)
    new_in = [] if (search or category_id or brand_id) else list(products.order_by('-id')[:10])
    shown = list(page_obj) + new_in

    product_ids = [p.id for p in shown]
    
    batch_prices = StockBatch.objects.filter(
        product_id__in=product_ids,
        remaining_qty__gt=0,
        selling_price__gt=0
    ).values('product_id').annotate(
        best_price=Min('selling_price')
    )
    batch_price_map = {bp['product_id']: bp['best_price'] for bp in batch_prices}
    
    cart = request.session.get('cart', {})
    cart_product_ids = set()
    cart_quantities = {}
    
    for key, item in cart.items():
        try:
            pid = int(item.get('product_id'))
            cart_product_ids.add(pid)
            cart_quantities[pid] = item.get('quantity', 0)
        except (ValueError, TypeError):
            pass
    
    for product in shown:
        product.available_stock = product.total_stock or 0
        
        if product.id in batch_price_map:
            base_price = batch_price_map[product.id]
            product.has_batch_price = True
        else:
            base_price = product.price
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
        
        product.in_cart = product.id in cart_product_ids
        product.cart_quantity = cart_quantities.get(product.id, 0)
    
    recently_viewed = RecentlyViewed.get_recently_viewed(request, limit=8)
    recently_viewed = enrich_recently_viewed_with_prices(recently_viewed, cart=cart)
    
    cache_key = 'live_visitor_count'
    live_visitor_count = cache.get(cache_key)
    if live_visitor_count is None:
        live_visitor_count = LiveVisitor.get_active_count(seconds=60)
        if live_visitor_count < 1:
            live_visitor_count = 1
        cache.set(cache_key, live_visitor_count, 10)
    
    company = cache.get('company_info')
    if not company:
        company = CompanyInfo.objects.first()
        cache.set('company_info', company, 300)
    
    categories = cache.get('all_categories')
    if not categories:
        categories = list(Category.objects.all().only('id', 'name', 'image'))
        cache.set('all_categories', categories, 600)
    
    brands = cache.get('all_brands')
    if not brands:
        brands = list(Brand.objects.all().only('id', 'name'))
        cache.set('all_brands', brands, 600)
    
    selected_category_name = ''
    if category_id:
        for cat in categories:
            if cat.id == category_id:
                selected_category_name = cat.name
                break
    
    selected_brand_name = ''
    if brand_id:
        for br in brands:
            if br.id == brand_id:
                selected_brand_name = br.name
                break
    
    # ✅ Delivery settings for banner
    delivery_settings = get_delivery_settings()

    # Talabat-style home: admin banners + featured stores (sirf kharab hone par khali, page nahi tootta)
    banners, featured_stores = [], []
    from ..geo import add_nearby, get_customer_location
    customer_loc = get_customer_location(request)
    try:
        from ...models import ShopBanner, VendorProfile
        banners = list(ShopBanner.live()[:8])
        for b in banners:
            b.target = b.get_link()
        live_vendors = Product.objects.filter(
            is_active=True, approval_status='approved', vendor__isnull=False
        ).values('vendor')
        from ..sponsored import sponsored_profile_ids
        spons_ids = sponsored_profile_ids()
        featured_stores = list(
            VendorProfile.objects.filter(is_approved=True, vendor__in=live_vendors)
            .select_related('vendor').order_by('business_name')[:200 if customer_loc else 12]
        )
        if spons_ids:       # sponsored stores 12 ki hadd se bahar hon tab bhi shamil
            have = {st.pk for st in featured_stores}
            featured_stores += list(
                VendorProfile.objects.filter(is_approved=True, vendor__in=live_vendors, pk__in=spons_ids - have)
                .select_related('vendor'))
        order = {'open': 0, 'busy': 1, 'closed': 2}
        from ..views_reviews import store_rating_map
        ratings = store_rating_map()
        for st in featured_stores:
            st.status = st.status_label
            st.sponsored = st.pk in spons_ids
            _r = ratings.get(st.vendor_id)
            st.rating_avg = _r['avg'] if _r else None
            st.rating_count = _r['count'] if _r else 0
        add_nearby(featured_stores, customer_loc)
        featured_stores.sort(key=lambda x: (order.get(x.status, 3), 0 if x.sponsored else 1, x.near_km))
        if spons_ids:
            from ..sponsored import record_impressions
            record_impressions(request, [st.pk for st in featured_stores[:max(12, len(spons_ids))] if st.sponsored])
        if len(featured_stores) > 12:       # sponsored ko pehle rakh kar 12 tak (baqi sab pehle jaise)
            featured_stores = featured_stores[:max(12, len(spons_ids))]
    except Exception as e:
        logger.error(f"Shop home banners/stores error: {e}")
        banners, featured_stores = [], []

    if not shop_flag('shop_banners_enabled'):
        banners = []
    if not shop_flag('shop_stores_enabled'):
        featured_stores = []

    # Info pill: stores ki asli delivery time (hybrid: vendor ki apni ya platform riders ki). Store card se takrao nahi hoga.
    store_eta = ''
    try:
        _open = [st for st in featured_stores if st.status != 'closed'] or featured_stores
        if _open:
            _lo = min(st.eff_time_min for st in _open)
            _hi = max(st.eff_time_max for st in _open)
            store_eta = f'{_lo}-{_hi} min' if _lo != _hi else f'{_lo} min'
    except Exception:
        store_eta = ''

    context = {
        'store_eta': store_eta,
        'banners': banners,
        'new_in': new_in,
        'club_cards': _club_cards(),
        'reco': _home_reco(request, search, category_id, brand_id),
        'reorder_widget': _home_reorder(request, search, category_id, brand_id),
        'featured_stores': featured_stores,
        'location_prompt': customer_loc is None,
        'home_nav': _home_nav(request, search, category_id, brand_id, delivery_settings, featured_stores),
        'company_name': company.name if company else 'Shop',
        'company': company,
        'products': page_obj,
        'page_obj': page_obj,
        'categories': categories,
        'brands': brands,
        'search': search,
        'original_search': original_search,
        'typo_corrected': typo_corrected,
        'selected_category': category_id,
        'selected_brand': brand_id,
        'selected_sort': sort,
        'selected_category_name': selected_category_name,
        'selected_brand_name': selected_brand_name,
        'total_products': paginator.count,
        'cart_count': get_cart_count_value(request),
        'recently_viewed': recently_viewed,
        'live_visitor_count': live_visitor_count,
        'delivery_settings': delivery_settings,
        'delivery_area': get_delivery_area(request),
        'delivery_cities': [c.title() for c in (delivery_settings.get('city_charges') or {}).keys() if c != 'other'],
        'delivery_area_groups': [(c, [a.label for a in items]) for c, items in DeliveryArea.grouped()],
    }
    return render(request, 'customer_portal/shop.html', context)
