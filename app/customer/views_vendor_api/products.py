"""products - part of views_vendor_api (split from the old single file; logic unchanged)."""

import logging
import re

from decimal import Decimal
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.db import transaction
from django.db.models import Case, F, FloatField, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.utils.timezone import now
from ...models import Brand, Category, Inventory, Product, Unit
from ...vendor_commission import commission_percent
from .. import vendor_stock
from ..thumbs import thumb_url
from ..views_vendor_portal import (
    MASTER_MODELS, MAX_IMAGE_BYTES, MAX_PRICE, _apply_product_edit, _auto_approve_products,
    _clean_product_form, _err_text, _save_new_product, _stock_warehouse, create_master_entry,
)
from ..views_vendor_tools import LOW_STOCK_DEFAULT, quick_update_product

from .core import _data, _err, _media_url, vendor_api
from .dashboard import _FALSE, _TRUE, _money
from .orders import _parse_page, _qty

logger = logging.getLogger('app.customer.views_vendor_api')


PRODUCTS_PAGE_SIZE = 20

PRODUCT_STATUSES = ('approved', 'pending', 'rejected')

PRODUCT_STOCK_FILTERS = ('low', 'out')

QUICK_UPDATE_MAX_ITEMS = 50


def _product_qs(vendor):
    """Vendor ke products + stock (shop wali warehouse) + threshold, ek hi query mein (N+1 nahi)."""
    wh = _stock_warehouse()
    if wh:
        stock_sq = (Inventory.objects.filter(product=OuterRef('pk'), warehouse=wh)
                    .order_by().values('stock')[:1])
        stk = Coalesce(Subquery(stock_sq, output_field=FloatField()), Value(0.0), output_field=FloatField())
    else:
        stk = Value(0.0, output_field=FloatField())
    thr = Case(When(low_stock_threshold__isnull=True, then=Value(float(LOW_STOCK_DEFAULT))),
               When(low_stock_threshold=0, then=Value(float(LOW_STOCK_DEFAULT))),
               default=F('low_stock_threshold'), output_field=FloatField())
    return (Product.objects.filter(vendor=vendor)
            .select_related('category', 'unit')
            .annotate(stk=stk, thr=thr))


def _stock_state(approval_status, stock, threshold):
    """'out' (khatam) | 'low' (kam) | 'ok'. Sirf approved product par (dashboard jaisa)."""
    if approval_status != 'approved':
        return 'ok'
    if stock <= 0:
        return 'out'
    return 'low' if stock <= threshold else 'ok'


def _product_json(p):
    stock = float(getattr(p, 'stk', 0) or 0)
    thr = float(getattr(p, 'thr', LOW_STOCK_DEFAULT) or LOW_STOCK_DEFAULT)
    approved = p.approval_status == 'approved'
    original = p.original_price if p.original_price and p.original_price > 0 else p.price
    return {
        'id': p.pk,
        'name': p.name,
        'image': _media_url(p.image),
        'thumb': thumb_url(p.image),
        'category': p.category.name if p.category_id else '',
        'unit': p.unit.name if p.unit_id else '',
        'barcode': p.barcode or '',
        'price': _money(p.price),                       # customer ko jo rate dikhta hai (discount ke baad)
        'original_price': _money(original),             # discount se pehle ka rate (quick edit isi ko badalta hai)
        'discount_percent': _money(p.discount_percentage),
        'stock': _qty(stock),
        'low_threshold': _qty(thr),
        'stock_state': _stock_state(p.approval_status, stock, thr),
        'approval_status': p.approval_status,
        'rejection_reason': (p.rejection_reason or '') if p.approval_status == 'rejected' else '',
        'is_active': bool(p.is_active),
        'visible': bool(approved and p.is_active),      # customer ko nazar aa raha hai?
        'can_toggle': approved,
        'can_edit_price': True,
        'needs_photo': not bool(p.image),               # Phase V9-B: card par "Photo lagayein"
    }


def _product_counts(vendor):
    """Chips ke badge: sab / approved / pending / rejected / kam stock / khatam (dashboard ke numbers ke barabar)."""
    rows = _product_qs(vendor).values('approval_status', 'stk', 'thr')
    c = {'all': 0, 'approved': 0, 'pending': 0, 'rejected': 0, 'low': 0, 'out': 0}
    for r in rows:
        c['all'] += 1
        c[r['approval_status']] = c.get(r['approval_status'], 0) + 1
        state = _stock_state(r['approval_status'], r['stk'] or 0, r['thr'] or LOW_STOCK_DEFAULT)
        if state in ('low', 'out'):
            c[state] += 1
    return c


@vendor_api(['GET', 'POST'])
def api_products(request, profile):
    """GET /api/vendor/products/?q=&status=approved|pending|rejected&stock=low|out&page=1
    (POST /api/vendor/products/ = naya product, dekhein `_product_create`)

    q: naam ya barcode. stock=low -> kam stock (>0 aur threshold tak), stock=out -> khatam. Page 20 ka; `has_more`.
    Ghalat status/stock value chupchap ignore (sab dikhao).
    """
    if request.method == 'POST':
        return _product_create(request, profile)
    vendor = profile.vendor
    q = (request.GET.get('q') or '').strip()[:60]
    status = request.GET.get('status', '')
    stock = request.GET.get('stock', '')
    page = _parse_page(request.GET.get('page'))

    qs = _product_qs(vendor)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(barcode__icontains=q))
    if status in PRODUCT_STATUSES:
        qs = qs.filter(approval_status=status)
    if stock == 'out':
        qs = qs.filter(approval_status='approved', stk__lte=0)
    elif stock == 'low':
        qs = qs.filter(approval_status='approved', stk__gt=0, stk__lte=F('thr'))
    else:
        stock = ''
    qs = qs.order_by('stk', 'name', 'pk') if stock else qs.order_by('-pk')

    start = (page - 1) * PRODUCTS_PAGE_SIZE
    rows = list(qs[start:start + PRODUCTS_PAGE_SIZE + 1])
    has_more = len(rows) > PRODUCTS_PAGE_SIZE
    rows = rows[:PRODUCTS_PAGE_SIZE]
    return JsonResponse({
        'ok': True,
        'generated_at': now().isoformat(),
        'page': page,
        'has_more': has_more,
        'q': q,
        'status': status if status in PRODUCT_STATUSES else '',
        'stock': stock,
        'counts': _product_counts(vendor),
        'products': [_product_json(p) for p in rows],
    })


def _fresh_product(vendor, pk):
    return _product_qs(vendor).filter(pk=pk).first()


@vendor_api(['POST'])
def api_product_toggle(request, profile, pk):
    """POST /api/vendor/products/<id>/toggle/   body (optional): {active: true|false}

    Web `vendor_product_toggle` ka rule: sirf approved product shop par show/hide hota hai (delete nahi).
    `active` bheja ho to wahi set hota hai (double tap/do phone se ulta na ho), warna ulta kar deta hai.
    Doosre vendor ka product -> 404.
    """
    vendor = profile.vendor
    d = _data(request)
    raw = d.get('active')
    if isinstance(raw, str):
        raw = raw.strip().lower()
    want = True if raw in _TRUE else False if raw in _FALSE else None

    with transaction.atomic():
        product = Product.objects.select_for_update().filter(pk=pk, vendor=vendor).first()
        if product is None:
            return _err('Product not found.', 404, code='not_found')
        if product.approval_status != 'approved':
            return _err('Only an approved product can be shown or hidden.', 409, code='not_approved')
        new_state = (not product.is_active) if want is None else want
        if new_state != product.is_active:
            Product.objects.filter(pk=product.pk).update(is_active=new_state)
    fresh = _fresh_product(vendor, pk)
    msg = 'Product ab shop par nazar aayega.' if new_state else 'Product shop se chhupa diya.'
    return JsonResponse({'ok': True, 'message': msg, 'product': _product_json(fresh),
                         'counts': _product_counts(vendor)})


def _stock_now(product, warehouse):
    if not warehouse:
        return 0.0
    return float(Inventory.objects.filter(product=product, warehouse=warehouse)
                 .values_list('stock', flat=True).first() or 0)


def _quick_items(d):
    """Body se items: {items:[{id, price, discount?, add?}]} ya ek product ka seedha {id, price, ...}."""
    items = d.get('items')
    if items is None and d.get('id') is not None:
        items = [d]
    if not isinstance(items, list):
        return None
    return items


def _raw(v):
    """JSON number/string dono ko web form jaisi string banao (Decimal parsing wahi chale)."""
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'x'
    return str(v).strip()


@vendor_api(['POST'])
def api_products_quick_update(request, profile):
    """POST /api/vendor/products/quick-update/

    Body: {items: [{id, price, discount (0-90, optional), add (naya stock, optional)}]}  (ek product ho to seedha
    {id, price, ...} bhi chalta hai). Validation aur kaam bilkul web quick-update wala
    (`quick_update_product`): price > 0, discount 0-90, add 0..1,000,000, batch repricing, transaction.atomic.
    Price na bheji ho to product ki maujooda original price hi rakhi jati hai (sirf stock add karna ho to).
    Har product alag: ek ghalat ho to baqi phir bhi save hote hain; `results` mein har ek ka nateeja.
    """
    vendor = profile.vendor
    d = _data(request)
    items = _quick_items(d)
    if not items:
        return _err('No products were sent.', 400, code='no_items')
    if len(items) > QUICK_UPDATE_MAX_ITEMS:
        return _err(f'No more than {QUICK_UPDATE_MAX_ITEMS} products at a time.', 400, code='too_many')

    pct = commission_percent(profile)
    warehouse = _stock_warehouse()
    results, changed, errors = [], 0, []
    seen = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            pid = int(it.get('id'))
        except (TypeError, ValueError):
            continue
        if pid in seen:
            continue
        seen.add(pid)
        product = Product.objects.filter(pk=pid, vendor=vendor).first()
        if product is None:                        # doosre vendor ka / maujood nahi: chupchap error, leak nahi
            results.append({'id': pid, 'status': 'error', 'error': 'Product not found.'})
            errors.append('Product not found.')
            continue
        price_raw = _raw(it.get('price'))
        if not price_raw:
            price_raw = str(product.original_price if product.original_price and product.original_price > 0
                            else product.price)
        discount_raw = _raw(it['discount']) if 'discount' in it else str(product.discount_percentage or 0)
        stock_before = _stock_now(product, warehouse)
        status, errs = quick_update_product(product, price_raw, discount_raw, _raw(it.get('add')) or '0',
                                            pct, vendor, warehouse)
        if status == 'changed':                    # Phase V10: stock add hua ho to history mein bhi likho
            added = vendor_stock.parse_qty(_raw(it.get('add')) or '0')
            if added:
                vendor_stock.log_quick_update_add(profile, product, added, stock_before,
                                                  _stock_now(product, warehouse))
        row = {'id': pid, 'status': status}
        if status == 'error':
            row['error'] = errs[0] if errs else 'Could not update.'
            errors.extend(errs)
        elif status == 'changed':
            changed += 1
        results.append(row)

    fresh = {p.pk: p for p in _product_qs(vendor).filter(pk__in=[r['id'] for r in results])}
    for r in results:
        if r['id'] in fresh:
            r['product'] = _product_json(fresh[r['id']])

    if changed and not errors:
        msg = f'{changed} product updated.' if changed == 1 else f'{changed} products updated.'
    elif changed:
        msg = f'{changed} updated, {len(errors)} had problems.'
    elif errors:
        msg = errors[0]
    else:
        msg = 'No changes found.'
    out = {'ok': bool(changed) or not errors, 'message': msg, 'changed': changed,
           'results': results, 'counts': _product_counts(vendor)}
    if not out['ok']:
        out['error'] = msg
        return JsonResponse(out, status=400)
    return JsonResponse(out)






_FORM_KEYS = ('name', 'description', 'category', 'brand', 'unit', 'price', 'discount_percentage', 'stock')

_REQUEST_KEY_RE = re.compile(r'^[A-Za-z0-9_-]{8,64}$')

NAME_MIN, NAME_MAX, DESC_MAX, MAX_DISCOUNT, MAX_STOCK = 3, 100, 2000, 90, 1_000_000


def _validation_err(errors, status=400):
    """Form ki ghaltiyan: error/message mein pehli, `errors` mein sab (app ek hi baar mein sab dikha sake)."""
    errors = [e for e in errors if e] or ['There is an error in the form']
    return JsonResponse({'ok': False, 'error': errors[0], 'message': errors[0], 'code': 'validation',
                         'errors': errors}, status=status)


def _current_form_value(product, key):
    """Edit mein jo field bheji hi nahi gayi uski maujooda value (web form wali string shakl mein)."""
    if key == 'name':
        return product.name or ''
    if key == 'description':
        return product.description or ''
    if key in ('category', 'brand', 'unit'):
        return str(getattr(product, key + '_id') or '')
    if key == 'price':
        base = product.original_price if product.original_price and product.original_price > 0 else product.price
        return str(base)
    if key == 'discount_percentage':
        return str(product.discount_percentage or 0)
    return '0'                                        # stock: edit mein "naya stock add" hota hai


def _form_post(d, product=None):
    """JSON/multipart body ko web form jaisi string dict banao (`_clean_product_form` ke `post` ke liye).

    `discount` bhi `discount_percentage` ki jagah chalta hai. Edit (`product` diya ho) mein jo key bheji hi na
    ho wo maujooda value rehti hai (partial update / sirf photo badalna); bheji hui khali key ghalti shumar hogi.
    """
    out = {}
    for k in _FORM_KEYS:
        src = k
        if k == 'discount_percentage' and k not in d and 'discount' in d:
            src = 'discount'
        if src in d:
            out[k] = _raw(d.get(src))
        elif product is not None:
            out[k] = _current_form_value(product, k)
        else:
            out[k] = ''
    return out


_BARCODE_RE = re.compile(r'^[A-Za-z0-9._-]{4,64}$')


def _parse_barcode(d, product=None):
    """Optional `barcode` (product ke packet wala). Returns (value, error).

    Khali / na bheja ho -> '' (naye product par auto barcode, edit par purana hi rahe).
    """
    code = _raw(d.get('barcode'))
    if not code or (product is not None and code == (product.barcode or '')):
        return '', None
    if not _BARCODE_RE.match(code):
        return '', 'Barcode must be 4 to 64 letters or numbers, without spaces'
    others = Product.objects.filter(barcode__iexact=code)
    if product is not None:
        others = others.exclude(pk=product.pk)
    if others.exists():
        return '', 'This barcode is already used by another product'
    return code, None


def _parse_purchase_rate(d):
    """Optional `purchase_rate` (vendor ka kharid rate). Returns (given, value, error).

    given=False -> key bheji hi nahi (kuch na badlo). Khali string/None -> value None (rate hata do).
    Warna 0 se bara aur MAX_PRICE tak.
    """
    if 'purchase_rate' not in d:
        return False, None, None
    raw = _raw(d.get('purchase_rate'))
    if raw == '':
        return True, None, None
    try:
        v = Decimal(raw)
        if v <= 0 or v > MAX_PRICE:
            raise ArithmeticError
        return True, v.quantize(Decimal('0.01')), None
    except Exception:
        return True, None, 'Enter a valid purchase rate (greater than 0) or leave it empty'



def _named(qs):
    return [{'id': o.pk, 'name': o.name} for o in qs.only('id', 'name').order_by('name')]


def _form_product_json(p, profile):
    """Edit form ke liye: product ki maujooda values (form ke field naamon mein)."""
    wh = _stock_warehouse()
    inv = Inventory.objects.filter(product=p, warehouse=wh).first() if wh else None
    base = p.original_price if p.original_price and p.original_price > 0 else p.price
    return {
        'id': p.pk,
        'name': p.name,
        'description': p.description or '',
        'category': p.category_id,
        'brand': p.brand_id,
        'unit': p.unit_id,
        'price': _money(base),
        'discount_percentage': _money(p.discount_percentage),
        'current_stock': _qty(inv.stock if inv else 0),
        'barcode': p.barcode or '',
        'purchase_rate': _money(p.purchase_rate) if p.purchase_rate is not None else None,
        'image': _media_url(p.image),
        'has_image': bool(p.image),
        'approval_status': p.approval_status,
        'rejection_reason': (p.rejection_reason or '') if p.approval_status == 'rejected' else '',
        'is_active': bool(p.is_active),
    }


@vendor_api(['GET'])
def api_product_form_data(request, profile):
    """GET /api/vendor/products/form-data/[?product=<id>]

    Form ke dropdown (categories, brands, units - web `_form_context` wali), limits, commission % aur
    auto-approve ka haal. `product` dein to us (apne) product ki maujooda values bhi (edit form ke liye);
    doosre vendor ka ya maujood na ho to 404.
    """
    out = {
        'ok': True,
        'categories': _named(Category.objects.all()),
        'brands': _named(Brand.objects.all()),
        'units': _named(Unit.objects.all()),
        'commission_percent': _money(commission_percent(profile)),
        'auto_approve': bool(_auto_approve_products()),
        'can_add': bool(_stock_warehouse()),
        'limits': {
            'name_min': NAME_MIN, 'name_max': NAME_MAX, 'description_max': DESC_MAX,
            'max_price': float(MAX_PRICE), 'purchase_rate_optional': True, 'max_discount': MAX_DISCOUNT, 'max_stock': MAX_STOCK,
            'max_image_mb': MAX_IMAGE_BYTES // (1024 * 1024), 'master_name_min': 2, 'master_name_max': 100,
        },
    }
    raw = request.GET.get('product')
    if raw not in (None, ''):
        try:
            pid = int(raw)
        except (TypeError, ValueError):
            pid = None
        product = Product.objects.filter(pk=pid, vendor=profile.vendor).select_related('category').first() \
            if pid else None
        if product is None:
            return _err('Product not found.', 404, code='not_found')
        out['product'] = _form_product_json(product, profile)
    return JsonResponse(out)


def _product_create(request, profile):
    """POST /api/vendor/products/   (JSON ya multipart; `image` file optional)

    Fields: name, description, category (id), brand (id), unit (id), price (discount se pehle ka rate),
    discount_percentage (ya `discount`), stock, image (file, optional), request_key (optional - double tap /
    retry par dobara product na bane).
    Validation + save web wala (`_clean_product_form`, `_save_new_product`). Auto-approve ho to live, warna pending.
    Bina photo wala product auto-approve par bhi pending rehta hai (`needs_photo`) jab tak photo na aaye.
    """
    vendor = profile.vendor
    if not _stock_warehouse():
        return _err('No warehouse is set for the shop, please contact the admin.', 409, code='no_warehouse')
    d = _data(request)

    rk = str(d.get('request_key') or '')
    rk = rk if _REQUEST_KEY_RE.match(rk) else ''
    done_key = lock_key = ''
    if rk:
        done_key = f'vendor_prod_add:{vendor.pk}:{rk}'
        lock_key = done_key + ':lock'
        prev = cache.get(done_key)
        if prev:
            fresh = _fresh_product(vendor, prev)
            if fresh is not None:
                return JsonResponse({'ok': True, 'message': 'This product has already been saved.', 'duplicate': True,
                                     'product': _product_json(fresh), 'counts': _product_counts(vendor),
                                     'needs_photo': not bool(fresh.image),
                                     'live': fresh.approval_status == 'approved'})
        if not cache.add(lock_key, 1, 30):
            return _err('The product is being saved, please wait a moment.', 409, code='in_progress')

    try:
        data, errors = _clean_product_form(request, editing=False, post=_form_post(d), files=request.FILES,
                                           require_image=False, require_stock=False, require_price=False)
        pr_given, pr_value, pr_err = _parse_purchase_rate(d)
        if pr_err:
            errors = list(errors) + [pr_err]
        data['barcode'], bc_err = _parse_barcode(d)
        if bc_err:
            errors = list(errors) + [bc_err]
        if errors:
            return _validation_err(errors)
        no_photo = data['image'] is None
        photo_failed = False
        try:
            product = _save_new_product(request, profile, _stock_warehouse(), data, user=profile.user,
                                        force_pending=no_photo)
        except ValidationError as exc:
            return _validation_err([_err_text(exc)])
        except Exception:
            logger.exception('Shopkeeper API product add error')
            product = None
            if not no_photo:
                # Phase V9-B: photo ki storage/upload fail ho to product na toote - bina photo ke save karo,
                # vendor ko batao ke photo dobara lagayein (edit se).
                try:
                    data['image'] = None
                    product = _save_new_product(request, profile, _stock_warehouse(), data, user=profile.user,
                                                force_pending=True)
                    no_photo = True
                    photo_failed = True
                except Exception:
                    logger.exception('Shopkeeper API product add retry (without photo) error')
            if product is None:
                return _err('Could not save the product, please try again.', 500, code='server')
        if pr_given and pr_value is not None:
            Product.objects.filter(pk=product.pk, vendor=vendor).update(purchase_rate=pr_value)
        if done_key:
            cache.set(done_key, product.pk, 600)
    finally:
        if lock_key:
            cache.delete(lock_key)

    live = product.approval_status == 'approved'
    if live:
        msg = 'Product is now listed in the shop!'
    elif photo_failed:
        msg = 'Product saved, but the photo could not be uploaded. Use "Add photo" on the product to try again.'
    elif no_photo:
        msg = 'Product saved. It can appear in the shop only after you add a photo.'
    else:
        msg = 'Product submitted. It will appear in the shop after admin approval.'
    return JsonResponse({'ok': True, 'message': msg, 'live': live, 'needs_photo': no_photo,
                         'photo_failed': photo_failed,
                         'product': _product_json(_fresh_product(vendor, product.pk)),
                         'counts': _product_counts(vendor)})


@vendor_api(['POST'])
def api_product_edit(request, profile, pk):
    """POST /api/vendor/products/<id>/   (JSON ya multipart)

    Web edit jaisa: price = discount se pehle ka rate, `stock` = naya stock JO ADD karna hai (0/khali = koi nahi).
    Jo field bheji hi na jaye wo waisi hi rehti hai (sirf photo badalna ho to sirf `image` bhejein).
    Naam/description/category/brand/photo badle to (auto-approve na ho) product dobara admin review mein jata hai;
    rejected product edit par dobara pending ho jata hai (`resubmitted`). Doosre vendor ka product -> 404.
    `request_key` (optional): retry / double tap par wohi tabdeeli (stock samet) dobara lagu nahi hoti (`duplicate`).
    """
    vendor = profile.vendor
    product = Product.objects.filter(pk=pk, vendor=vendor).first()
    if product is None:
        return _err('Product not found.', 404, code='not_found')
    d = _data(request)

    # Phase V9-B: photo upload lambi request hai - jawab raste mein kho jaye to retry par stock dobara jama na ho
    # (edit mein stock "add" hota hai). App edit par bhi `request_key` bhejti hai.
    rk = str(d.get('request_key') or '')
    rk = rk if _REQUEST_KEY_RE.match(rk) else ''
    done_key = lock_key = ''
    if rk:
        done_key = f'vendor_prod_edit:{vendor.pk}:{pk}:{rk}'
        lock_key = done_key + ':lock'
        if cache.get(done_key):
            fresh = _fresh_product(vendor, pk)
            if fresh is not None:
                return JsonResponse({'ok': True, 'message': 'This change has already been applied.', 'duplicate': True,
                                     'resubmitted': False, 'live': fresh.approval_status == 'approved',
                                     'needs_photo': not bool(fresh.image), 'product': _product_json(fresh),
                                     'counts': _product_counts(vendor)})
        if not cache.add(lock_key, 1, 30):
            return _err('The update is in progress, please wait a moment.', 409, code='in_progress')

    try:
        data, errors = _clean_product_form(request, editing=True, post=_form_post(d, product), files=request.FILES,
                                           require_image=False, require_price=product.price > 0)
        pr_given, pr_value, pr_err = _parse_purchase_rate(d)
        if pr_err:
            errors = list(errors) + [pr_err]
        data['barcode'], bc_err = _parse_barcode(d, product)
        if bc_err:
            errors = list(errors) + [bc_err]
        if errors:
            return _validation_err(errors)
        had_photo = bool(product.image)
        new_photo = data['image'] is not None
        try:
            with transaction.atomic():
                locked = Product.objects.select_for_update().filter(pk=pk, vendor=vendor).first()
                if locked is None:
                    return _err('Product not found.', 404, code='not_found')
                resubmitted = _apply_product_edit(profile, locked, data, _stock_warehouse())
                if pr_given:
                    Product.objects.filter(pk=locked.pk, vendor=vendor).update(purchase_rate=pr_value)
        except ValidationError as exc:
            return _validation_err([_err_text(exc)])
        except Exception:
            logger.exception('Shopkeeper API product edit error')
            if new_photo:
                return _err('Could not upload the photo, please try again. The rest of the data is unchanged.', 500,
                            code='server')
            return _err('Could not update, please try again.', 500, code='server')
        fresh = _fresh_product(vendor, pk)
        live = fresh.approval_status == 'approved'
        if resubmitted:
            msg = ('Photo changed. The product has been sent for admin review again.' if new_photo
                   else 'Updated. The change has been sent for admin review again.')
        elif new_photo and not had_photo:
            msg = ('Photo added, the product is now live!' if live
                   else 'Photo added. The product will appear in the shop after admin approval.')
        elif new_photo:
            msg = 'Photo changed.'
        else:
            msg = 'Product updated.'
        if done_key:
            cache.set(done_key, 1, 600)
        return JsonResponse({'ok': True, 'message': msg, 'resubmitted': resubmitted, 'live': live,
                             'needs_photo': not bool(fresh.image), 'product': _product_json(fresh),
                             'counts': _product_counts(vendor)})
    finally:
        if lock_key:
            cache.delete(lock_key)


@vendor_api(['POST'])
def api_create_master(request, profile, kind):
    """POST /api/vendor/masters/<category|brand|unit>/   body: {name}

    "+" button: naya Category/Brand/Unit (web `create_master_entry`). Wohi naam pehle se ho to wohi wapas
    (`existed: true`). Ghalat kind -> 404.
    """
    if kind not in MASTER_MODELS:
        return _err('Item not found.', 404, code='not_found')
    payload, status = create_master_entry(profile.user_id, kind, _data(request).get('name', ''))
    if not payload.get('success'):
        msg = payload.get('message') or 'Could not save.'
        return _err(msg, status if status != 200 else 400, code='validation')
    return JsonResponse({'ok': True, 'kind': kind, 'id': payload['id'], 'name': payload['name'],
                         'existed': bool(payload.get('existed')),
                         'message': 'It already exists, so that one was selected.' if payload.get('existed')
                         else 'New name added.'})
