"""
Guest checkout: bina login / account ke order (customer app + website dono isi API se).

Endpoints (login ZAROORI NAHI):
    POST api/customer/guest/otp/send/         phone par WhatsApp OTP
    POST api/customer/guest/otp/verify/       code check -> `otp_token` (30 minute)
    POST api/customer/guest/order/            naam + phone + address + items (+ otp_token) -> order ban jata hai
    GET  api/customer/guest/track/<token>/    order ka status (JSON)
    GET  shop/track/g/<token>/                customer ke liye saaf tracking page (WhatsApp / SMS link)

Qaide (security):
- Sirf Cash on Delivery. Udhaar / wallet / coupon guest ke liye nahi.
- Guest ka apna Customer banta hai: customer_code `GST-<phone ke digits>`. Same phone se dobara order aaye to wahi
  guest customer use hota hai (duplicate nahi banta, history jud jati hai).
- Agar wo phone pehle se kisi REGISTERED / ERP customer ka hai to guest order nahi banta (code `phone_registered`):
  warna koi bhi kisi ke account / udhaar par order laga sakta tha. Unhein login karna hai.
- Rate limit: IP par aur phone par (settings se badal sakte hain, neeche).
- Tracking link mein signed lamba token hota hai (order number nahi), aur page par poora phone / address nahi.
- Admin ko order par "GUEST" nishan milta hai (notes + notification).

Settings (sab optional, P1/settings.py):
    GUEST_ORDER_ENABLED        True
    GUEST_ORDER_IP_LIMIT       10   orders / ghanta / IP
    GUEST_ORDER_PHONE_LIMIT    5    orders / ghanta / phone
    GUEST_ORDER_MAX_TOTAL      0    guest order ki zyada se zyada raqam (0 = hadd nahi)
    GUEST_TRACK_MAX_AGE_DAYS   60   tracking link kitne din chalta hai
    GUEST_OTP_MODE             'first'  'first' = naye (ghair-verified) number par OTP, verified number par dobara nahi
                                        'always' = har guest order par OTP, 'off' = OTP band
    GUEST_OTP_TRUST_DAYS       30   verify hone ke baad number itne din OTP ke baghair chalta hai ('first' mode)
    GUEST_OTP_ABOVE            0    is raqam se bade guest order par OTP hamesha (0 = band)
    GUEST_OTP_IP_LIMIT         10   OTP bhejne ki hadd / ghanta / IP
    GUEST_CONFIRM_ABOVE        0    is raqam se bade guest order par admin ko "phone karke confirm karo" ka nishan
                                    (0 = band). Asal hold (awaiting_call): vendor ko tab tak order nahi dikhta, admin order page se "Call confirmed" dabata hai.

Admin (app/customer/views_guest_admin.py): order list / detail par GUEST badge, "Block this number" aur
"Call confirmed" buttons. Block ki hui phone se guest order / OTP dono band (people/blocked/ page se hata sakte hain).

OTP sirf tab lazmi hota hai jab WhatsApp OTP configured ho (app/utils/whatsapp_otp.py: WHATSAPP_PHONE_NUMBER_ID,
WHATSAPP_ACCESS_TOKEN, WHATSAPP_OTP_TEMPLATE). Configured na ho to guest order OTP ke baghair chalta hai (pehle jaisa).
"""
import html
import json
import logging
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.utils.timezone import now
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.gzip import gzip_page
from django.views.decorators.http import require_http_methods

from ..models import Customer, CustomerOrderKey, CustomerOTP, SaleOrder, SaleOrderItem
from ..utils import whatsapp_otp
from ..utils.blacklist import blocked_identity
from ..utils.default_warehouse import get_default_warehouse
from . import cart_options
from . import deals as deals_logic
from . import offers
from . import guest_abuse, store_orders
from . import tax as tax_logic
from .views_customer_api import _data, _err, _no_store, _rate_hit, _s, _secure
from .views_customer_cart import MAX_QTY, ZERO, _int, _money, build_cart
from .views_customer_auth import get_client_ip, is_valid_phone, normalize_phone
from .views_customer_checkout import (DUPLICATE_WINDOW, KEY_RE, VALID_DELIVERY, _live_calc_cart)
from .views_customer_home import _f
from .views_customer_orders import (ACTIVE_STATUSES, STAGE_LABEL, _delivery_of, _display_status, _eta, _rider_json,
                                    _stage, _timeline)
from .views_customer_portal import calculate_cart_data
from .views_stores import CURRENCY

logger = logging.getLogger(__name__)

GUEST_PREFIX = 'GST-'
TRACK_SALT = 'customer-guest-track'
OTP_SALT = 'customer-guest-otp'
OTP_TOKEN_SECONDS = 30 * 60
OTP_RESEND_SECONDS = 60
OTP_VALID_SECONDS = 5 * 60
MAX_LINES = 30
CALL_FLAG = '☎️ CONFIRM BY CALL'
CALL_DONE = '✅ CALL CONFIRMED'


def is_guest_order(order):
    code = getattr(getattr(order, 'customer', None), 'customer_code', '') or ''
    return code.startswith(GUEST_PREFIX)


def needs_confirm_call(order):
    """Asal flag awaiting_call; purane orders (flag se pehle ke) ke liye notes wala fallback."""
    if getattr(order, 'awaiting_call', False):
        return True
    notes = order.notes or ''
    return CALL_FLAG in notes and CALL_DONE not in notes


class _Fail(Exception):
    def __init__(self, response):
        self.response = response


# ---------------------------------------------------------------- tracking token

def make_track_token(order):
    return signing.dumps({'o': order.pk}, salt=TRACK_SALT)


def _order_from_token(token):
    days = int(getattr(settings, 'GUEST_TRACK_MAX_AGE_DAYS', 60) or 60)
    try:
        payload = signing.loads(token, salt=TRACK_SALT, max_age=days * 86400)
    except signing.BadSignature:
        return None
    pk = payload.get('o')
    if not pk:
        return None
    return (SaleOrder.objects.select_related('customer', 'vendor').filter(pk=pk).first())


def track_url(request, order):
    base = getattr(settings, 'SITE_URL', '') or (request.build_absolute_uri('/').rstrip('/') if request else '')
    return f'{base}/shop/track/g/{make_track_token(order)}/'


# ---------------------------------------------------------------- OTP (WhatsApp)

def _otp_mode():
    mode = str(getattr(settings, 'GUEST_OTP_MODE', 'first') or 'first').lower()
    return mode if mode in ('first', 'always', 'off') else 'first'


def _otp_active():
    """OTP tabhi lagta hai jab mode off na ho aur WhatsApp OTP configured ho (warna bhejne ka tareeqa hi nahi)."""
    return _otp_mode() != 'off' and whatsapp_otp.is_configured()


def _make_otp_token(phone):
    return signing.dumps({'p': phone}, salt=OTP_SALT)


def _otp_token_ok(token, phone):
    if not token or not isinstance(token, str):
        return False
    try:
        payload = signing.loads(token, salt=OTP_SALT, max_age=OTP_TOKEN_SECONDS)
    except signing.BadSignature:
        return False
    return payload.get('p') == phone


def _phone_trusted(phone):
    """Is number ka OTP pehle verify ho chuka hai (GUEST_OTP_TRUST_DAYS ke andar)?"""
    days = int(getattr(settings, 'GUEST_OTP_TRUST_DAYS', 30) or 0)
    if days <= 0:
        return False
    return CustomerOTP.objects.filter(phone=phone, purpose='order', is_used=True,
                                      created_at__gte=now() - timedelta(days=days)).exists()


def _otp_required_response(phone):
    return _err('Please verify your phone number with the OTP sent on WhatsApp.', 403, code='otp_required',
                otp_required=True, otp_channel='whatsapp')


def _blocked_response(phone):
    """Admin ne is phone ko block kiya ho to jawab (warna None)."""
    if blocked_identity(phone=phone):
        return _err('Orders from this phone number are not allowed. Please call the shop.', 403, code='blocked')
    return None


def _is_other_account(phone):
    """Phone kisi registered / ERP customer ka hai (guest ka nahi)?"""
    code = Customer.objects.filter(contact_number=phone).values_list('customer_code', flat=True).first()
    return code is not None and not (code or '').startswith(GUEST_PREFIX)


# ---------------------------------------------------------------- guest -> account (Step 3)

def is_guest_code(code):
    return (code or '').startswith(GUEST_PREFIX)


def guest_register_gate(phone, otp_token):
    """Register ke waqt: ye phone kisi GST- guest ka hai to us ka OTP token lazmi hai.

    Wapas (guest_customer, error_response):
      - phone kisi ka nahi            -> (None, None)   naya customer, purana raasta
      - phone registered / ERP ka     -> (None, None)   purana raasta (409 phone_exists wahan se aata hai)
      - guest + token theek           -> (guest, None)
      - guest + token nahi / ghalat   -> (guest, jawab)  otp_required (ya otp_unavailable agar WhatsApp OTP laga hi nahi)
    """
    cust = Customer.objects.filter(contact_number=phone).first()
    if cust is None or not is_guest_code(cust.customer_code):
        return None, None
    if _otp_token_ok(otp_token, phone):
        return cust, None
    if not whatsapp_otp.is_configured():
        return cust, _err('OTP is not available right now. Please call the shop to create your account.', 503,
                          code='otp_unavailable')
    return cust, _otp_required_response(phone)


def _unique_customer_code(user_id):
    code = f'CUS-{user_id:05d}'
    n = 1
    while Customer.objects.filter(customer_code=code).exists():   # ERP ka purana CUS- code takrane se bachao
        code, n = f'CUS-{user_id:05d}-{n}', n + 1
    return code


def upgrade_guest_to_account(guest_pk, *, full_name, phone, email, city, address, password, signup_device=''):
    """Guest Customer hi account ban jata hai (naya Customer nahi), taake purane orders khud jud jayen.

    transaction.atomic ke ANDAR bulayein. Wapas (user, customer, profile). Guest ab guest na raha ho
    (kisi ne ek hi waqt mein dobara register kar liya) to _Fail (409 phone_exists).
    """
    from django.contrib.auth.models import User
    from ..models import CustomerAddress, CustomerProfile

    cust = Customer.objects.select_for_update().filter(pk=guest_pk).first()
    if cust is None or not is_guest_code(cust.customer_code):
        raise _Fail(_err('This phone number is already registered. Please log in.', 409, code='phone_exists'))

    base = phone.replace('+', '').replace(' ', '')
    username, n = base, 1
    while User.objects.filter(username=username).exists():
        username, n = f'{base}_{n}', n + 1
    parts = full_name.split()
    user = User.objects.create_user(username=username, email=email, password=password,
                                    first_name=parts[0] if parts else '',
                                    last_name=' '.join(parts[1:]))

    last = (SaleOrder.objects.filter(customer=cust).exclude(delivery_address='')
            .exclude(delivery_address__isnull=True).order_by('-id').first())
    typed = f'{address}, {city}'
    cust.name = full_name
    cust.email = email
    cust.address = typed
    cust.customer_code = _unique_customer_code(user.id)       # GST-... -> CUS-xxxxx
    cust.save(update_fields=['name', 'email', 'address', 'customer_code'])

    profile = CustomerProfile.objects.create(
        customer=cust, user=user, phone_verified=True, email_verified=True,
        last_login_at=now(), signup_device=signup_device)

    last_addr = ((last.delivery_address or '').strip()[:255] if last else '')
    if last_addr:
        # default = jahan pichla order gaya; register form wala address alag ho to wo bhi (default nahi)
        CustomerAddress.objects.create(customer=cust, address_type='home', full_name=full_name, phone=phone,
                                       address_line_1=last_addr, city=city, is_default=True)
        if address.strip().lower() not in last_addr.lower():
            CustomerAddress.objects.create(customer=cust, address_type='other', full_name=full_name, phone=phone,
                                           address_line_1=address[:255], city=city, is_default=False)
    else:
        CustomerAddress.objects.create(customer=cust, address_type='home', full_name=full_name, phone=phone,
                                       address_line_1=address[:255], city=city, is_default=True)
    return user, cust, profile


# ---------------------------------------------------------------- helpers

def _guest_items(raw):
    """Body ki items list -> web cart jaisa dict. (dict, error_message)."""
    if not isinstance(raw, list) or not raw:
        return None, 'Your cart is empty'
    if len(raw) > MAX_LINES:
        return None, 'Too many items in one order'
    items = {}
    for row in raw:
        if not isinstance(row, dict):
            return None, 'Invalid items'
        pid = _int(row.get('product_id'))
        qty = _int(row.get('quantity', 1))
        if not pid or pid < 1 or qty is None or qty < 1:
            return None, 'Invalid product or quantity'
        if qty > MAX_QTY:
            return None, f'Quantity is too high (maximum {MAX_QTY})'
        opts = row.get('option_ids') or []
        if not isinstance(opts, list) or len(opts) > 20:
            return None, 'Invalid options'
        opt_ids = [i for i in (_int(o) for o in opts) if i]
        key = str(pid)
        if key in items:                              # cart pid se chalti hai: same product ki qty jod do
            items[key]['quantity'] = min(items[key]['quantity'] + qty, MAX_QTY)
        else:
            note = row.get('note')
            items[key] = {'product_id': pid, 'quantity': qty, 'price': 0, 'option_ids': opt_ids,
                          'options_extra': 0,
                          'note': note.strip()[:200] if isinstance(note, str) else ''}
    return items, None


def _guest_customer(name, phone, address):
    """Guest ka Customer (row lock ke sath). Registered / ERP customer ho to _Fail."""
    cust = Customer.objects.select_for_update().filter(contact_number=phone).first()
    if cust is None:
        digits = ''.join(ch for ch in phone if ch.isdigit())
        try:
            with transaction.atomic():
                cust = Customer.objects.create(name=name, contact_number=phone, address=address,
                                               customer_code=f'{GUEST_PREFIX}{digits}')
        except IntegrityError:                         # do guest ek hi waqt: doosra wala pakad lo
            cust = Customer.objects.select_for_update().filter(contact_number=phone).first()
            if cust is None:
                raise
    if not (cust.customer_code or '').startswith(GUEST_PREFIX):
        raise _Fail(_err('This phone number already has an account with us. Please log in to place your order, '
                         'or call the shop.', 403, code='phone_registered'))
    cust.name = name
    cust.address = address
    cust.save(update_fields=['name', 'address'])
    return cust


def _drop_pin(d):
    """Optional map pin (lat/lng). Ghalat ho to chhor do (order nahi rukta)."""
    try:
        lat, lng = float(d.get('lat')), float(d.get('lng'))
    except (TypeError, ValueError):
        return {}
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return {}
    return {'delivery_lat': Decimal(str(round(lat, 7))), 'delivery_lng': Decimal(str(round(lng, 7)))}


def _after_commit(order_id, final_total, needs_call=False):
    def run():
        try:
            order = SaleOrder.objects.select_related('customer', 'vendor').filter(pk=order_id).first()
            if order is None:
                return
            if not order.awaiting_call:       # Step 6: hold wale order par vendor ko notification nahi (admin confirm par jayegi)
                try:
                    store_orders.notify_vendor_new_order(order)
                except Exception:
                    logger.exception('guest order: vendor notify failed (order %s)', order.order_no)
            try:
                from . import guest_whatsapp
                guest_whatsapp.notify(order.pk, 'received')       # tracking link ke saath (template tay ho tab)
            except Exception:
                logger.exception('guest order: whatsapp failed (order %s)', order.order_no)
            try:
                store_orders.notify_admins(
                    (f'☎️ CALL to confirm - GUEST Order {order.customer.name}' if needs_call
                     else f'🧾 GUEST Order - {order.customer.name}'),
                    (f'Order #{order.order_no} (no login)\nAmount: Rs. {final_total:,.2f}\n'
                     f'Phone: {order.customer.contact_number}\nItems: {order.items.count()}'),
                    link=f'/orders/sale/{order.id}/', kind='sale', email=False)
            except Exception:
                logger.exception('guest order: admin notify failed (order %s)', order.order_no)
        except Exception:
            logger.exception('guest order: after-order hooks failed (order %s)', order_id)

    transaction.on_commit(run)


# ---------------------------------------------------------------- POST guest/order/

@csrf_exempt
@require_http_methods(['POST'])
@_no_store
def api_guest_order(request):
    """App / API ka darwaza: body parh kar `create_guest_order` ko bulata hai (asal kaam wahin hai)."""
    d = _data(request)
    ok, payload, status = create_guest_order(
        request, d.get('name'), d.get('phone'), d.get('address'), d.get('items'),
        delivery_type=d.get('delivery_type'), lat=d.get('lat'), lng=d.get('lng'),
        idempotency_key=d.get('idempotency_key'), expected_total=d.get('expected_total'),
        otp_token=d.get('otp_token'), scheduled_for=d.get('scheduled_for'))
    return JsonResponse(payload, status=status)


def create_guest_order(request, name, phone, address, items, delivery_type='standard', lat=None, lng=None,
                       idempotency_key='', expected_total=None, otp_token='', scheduled_for=''):
    """Guest order ka ASAL kaam: app (api_guest_order) aur website (place_guest_order) dono yahi bulate hain,
    taake logic ek hi jagah rahe.

    Wapas (ok, payload, status): payload JSON jaisa dict hai (kamyabi par order / tracking_url / track_token ...,
    nakami par `code` aur `message`). Qaide / error codes wahi hain jo module ke shuru mein likhe hain.
    """
    d = {'name': name, 'phone': phone, 'address': address, 'items': items, 'delivery_type': delivery_type,
         'lat': lat, 'lng': lng, 'idempotency_key': idempotency_key, 'expected_total': expected_total,
         'otp_token': otp_token, 'scheduled_for': scheduled_for}
    resp = _place_guest_order(request, d)
    try:
        payload = json.loads(resp.content.decode('utf-8'))
    except ValueError:                                   # aisa hona nahi chahiye; phir bhi crash nahi
        payload = {'ok': False, 'code': 'error', 'message': 'Something went wrong. Please try again.'}
    return bool(payload.get('ok')), payload, resp.status_code


def _place_guest_order(request, d):
    if not getattr(settings, 'GUEST_ORDER_ENABLED', True):
        return _err('Ordering without an account is not available right now. Please log in.', 403,
                    code='guest_disabled')

    name = _s(d, 'name', 100)
    phone_raw = _s(d, 'phone', 20)
    address = _s(d, 'address', 500)
    if len(name) < 3:
        return _err('Enter your name', code='name')
    if not phone_raw or not is_valid_phone(phone_raw):
        return _err('Enter a valid phone number (03XXXXXXXXX)', code='phone')
    if len(address) < 10:
        return _err('Enter your full delivery address (area, building, landmark)', code='address')
    phone = normalize_phone(phone_raw)
    blocked = _blocked_response(phone)
    if blocked is not None:
        return blocked

    key = _s(d, 'idempotency_key', 80)
    if not KEY_RE.match(key):
        return _err('Invalid order key (8-64 letters/numbers)', code='bad_key')

    ip = get_client_ip(request) or ''
    if _rate_hit(f'guest_order_ip:{ip}', getattr(settings, 'GUEST_ORDER_IP_LIMIT', 10), 3600) or \
            _rate_hit(f'guest_order_phone:{phone}', getattr(settings, 'GUEST_ORDER_PHONE_LIMIT', 5), 3600):
        return _err('Too many orders. Please try again in a little while or call the shop.', 429,
                    code='rate_limited')

    otp_on = _otp_active()
    token_ok = otp_on and _otp_token_ok(d.get('otp_token'), phone)
    if otp_on and not token_ok and (_otp_mode() == 'always' or not _phone_trusted(phone)
                                    or guest_abuse.strict_otp_for(phone)):      # Step 8: shak wala phone, har baar OTP (setting)
        if _is_other_account(phone):                     # OTP se pehle saaf jawab (OTP bhejna bekar hota)
            return _err('This phone number already has an account with us. Please log in to place your order, '
                        'or call the shop.', 403, code='phone_registered')
        return _otp_required_response(phone)

    items, bad = _guest_items(d.get('items'))
    if bad:
        return _err(bad, code='bad_items')

    dt = _s(d, 'delivery_type', 20) or 'standard'
    if dt not in VALID_DELIVERY:
        dt = 'standard'
    payment = 'cod'                                    # guest ke liye sirf Cash on Delivery

    expected = None
    if d.get('expected_total') not in (None, ''):
        try:
            expected = Decimal(str(d.get('expected_total'))).quantize(Decimal('0.01'))
        except Exception:
            return _err('Invalid expected total', code='bad_total')

    try:
        with transaction.atomic():
            customer = _guest_customer(name, phone, address)

            prev = CustomerOrderKey.objects.select_related('order').filter(customer=customer, key=key).first()
            if prev is not None and prev.order_id:
                return JsonResponse({'ok': True, 'duplicate': True, 'message': 'This order has already been placed.',
                                     'order': _order_json(prev.order),
                                     'tracking_url': track_url(request, prev.order),
                                     'track_token': make_track_token(prev.order),
                                     'confirmation_call': needs_confirm_call(prev.order)})

            dcust = SimpleNamespace(address=address)
            payload, new_items = build_cart(items, dcust)
            calc = _live_calc_cart(new_items, payload)
            if not calc:
                raise _Fail(_err('These items are not available right now', 409, code='cart_invalid', cart=payload))
            if not payload['can_checkout']:
                raise _Fail(_err(payload['checkout_message'] or 'There is a problem with your cart', 409,
                                 code='cart_invalid', cart=payload))

            data = calculate_cart_data(calc, customer=dcust, delivery_type='standard')
            types = [o['type'] for o in data['delivery_options']]
            selected = dt if dt in types else 'standard'
            if selected != 'standard':
                data = calculate_cart_data(calc, customer=dcust, delivery_type=selected)
            subtotal = _money(data['subtotal'])
            delivery = _money(data['delivery_charges'])

            offer = offers.prepare(calc, data, customer, {}, lock=True)
            deals_discount = _money(offer['deals_discount'])
            pro_waived = _money(offer['pro_waived'])
            discount = deals_discount
            fee = max(ZERO, delivery - pro_waived)
            total = max(ZERO, subtotal + delivery - (discount + pro_waived))

            max_total = Decimal(str(getattr(settings, 'GUEST_ORDER_MAX_TOTAL', 0) or 0))
            if max_total > 0 and total > max_total:
                raise _Fail(_err(f'Orders above Rs. {max_total:,.0f} need an account. Please log in or call the shop.',
                                 403, code='guest_limit'))

            otp_above = Decimal(str(getattr(settings, 'GUEST_OTP_ABOVE', 0) or 0))
            if otp_on and otp_above > 0 and total > otp_above and not token_ok:
                raise _Fail(_otp_required_response(phone))

            confirm_above = Decimal(str(getattr(settings, 'GUEST_CONFIRM_ABOVE', 0) or 0))
            needs_call = confirm_above > 0 and total > confirm_above

            try:
                when = store_orders.parse_schedule(_s(d, 'scheduled_for', 40))
            except (ValueError, TypeError):
                raise _Fail(_err('Invalid schedule time', code='bad_schedule'))
            store_error = store_orders.validate_cart_for_order(calc, subtotal, when)
            if store_error:
                raise _Fail(_err(store_error, 409, code='cart_invalid', cart=payload))

            if expected is not None and abs(expected - total) >= Decimal('0.01'):
                raise _Fail(_err('Prices have changed. Please check the new total and place the order again.', 409,
                                 code='price_changed', total=_f(total)))

            warehouse = get_default_warehouse()
            if warehouse is None:
                raise _Fail(_err('Your order cannot be placed right now. Please try again in a little while.', 503,
                                 code='no_warehouse'))
            need, names = {}, {}
            for it in calc.values():
                pid = _int(it['product_id'])
                need[pid] = need.get(pid, 0) + it['quantity']
                names.setdefault(pid, it.get('name') or f'#{pid}')
            for pid in sorted(need):
                stock_error = store_orders.check_and_lock_stock(
                    {'line': {'product_id': pid, 'quantity': need[pid], 'name': names[pid]}}, warehouse)
                if stock_error:
                    raise _Fail(_err(stock_error, 409, code='out_of_stock', product_id=pid))

            recent = SaleOrder.objects.filter(customer=customer, status='pending',
                                              created_at__gte=now() - DUPLICATE_WINDOW).first()
            if recent is not None:
                raise _Fail(_err(f'Your order #{recent.order_no} was just placed.', 409, code='duplicate_recent',
                                 order=_order_json(recent), tracking_url=track_url(request, recent)))

            fields = {**store_orders.store_order_fields(calc, data, payment), 'delivery_fee': fee}
            if when:
                fields['scheduled_for'] = when
            eta = (data.get('delivery_info') or {}).get('time_estimate') or ''
            order = SaleOrder.objects.create(
                **fields, **(_drop_pin(d) if selected != 'pickup' else {}),
                customer=customer, warehouse=warehouse, order_date=now(), status='pending',
                notes=(f"🧾 GUEST ORDER (no login)\nGuest: {name}, {phone}\nPayment: {payment}\n"
                       f"Delivery: {selected}\nDelivery Charge: Rs. {fee}\nTime: {eta}\nAddress: {address}"
                       + (f"\n{CALL_FLAG} before processing (guest order above Rs. {confirm_above:,.0f})"
                          if needs_call else '')),
                awaiting_call=needs_call,         # Step 6: asal hold, vendor ko tab tak dikhega nahi
                discount_value=discount, pro_delivery_waived=pro_waived,
                delivery_address=address if selected != 'pickup' else '',
                advance_payment=fee, created_by=None, client_ip=ip or None,
            )
            for it in calc.values():
                SaleOrderItem.objects.create(order=order, product_id=_int(it['product_id']),
                                             qty=it['quantity'], price=Decimal(str(it['price'])),
                                             options_text=it.get('options_text') or '',
                                             options_key=cart_options.order_line_key(it.get('option_ids')),
                                             options_extra=Decimal(str(it.get('options_extra') or 0)))
            if offer['deals']:
                deals_logic.record(order, {'deals': offer['deals']})
            tax_logic.stamp_order(order)

            try:
                with transaction.atomic():
                    CustomerOrderKey.objects.create(customer=customer, key=key, order=order)
            except IntegrityError:
                raise _Fail(_err('This order has already been placed.', 409, code='key_used'))

            _after_commit(order.pk, total, needs_call)
            store_orders.email_new_order(order, request)
    except _Fail as f:
        return f.response

    order = SaleOrder.objects.get(pk=order.pk)
    return JsonResponse({'ok': True, 'duplicate': False, 'message': 'Your order has been received!',
                         'order': _order_json(order), 'tracking_url': track_url(request, order),
                         'track_token': make_track_token(order), 'confirmation_call': needs_call}, status=201)


def _order_json(order):
    items = list(order.items.all())
    subtotal = sum(((i.price or ZERO) * Decimal(str(i.qty or 0)) for i in items), ZERO) if items else ZERO
    return {
        'id': order.pk, 'order_no': order.order_no, 'status': order.status,
        'subtotal': _f(subtotal), 'delivery_fee': _f(order.delivery_fee), 'discount': _f(order.discount_value),
        'total': _f(store_orders.order_payable_total(order)), 'currency': CURRENCY, 'payment_method': 'cod',
        'items_count': sum(int(i.qty) for i in items), 'guest': True,
        'created_at': order.created_at.isoformat() if order.created_at else None,
    }


# ---------------------------------------------------------------- POST guest/otp/send/ , guest/otp/verify/

def _phone_from(d):
    phone_raw = _s(d, 'phone', 20)
    if not phone_raw or not is_valid_phone(phone_raw):
        return None
    return normalize_phone(phone_raw)


@csrf_exempt
@require_http_methods(['POST'])
@_no_store
def api_guest_otp_send(request):
    if not getattr(settings, 'GUEST_ORDER_ENABLED', True):
        return _err('Ordering without an account is not available right now. Please log in.', 403,
                    code='guest_disabled')
    d = _data(request)
    phone = _phone_from(d)
    if phone is None:
        return _err('Enter a valid phone number (03XXXXXXXXX)', code='phone')
    blocked = _blocked_response(phone)
    if blocked is not None:
        return blocked
    if not whatsapp_otp.is_configured():
        return _err('OTP is not available right now. Please call the shop to place your order.', 503,
                    code='otp_unavailable')
    ip = get_client_ip(request) or ''
    if _rate_hit(f'guest_otp_ip:{ip}', getattr(settings, 'GUEST_OTP_IP_LIMIT', 10), 3600):
        return _err('Too many attempts. Please try again in a little while.', 429, code='rate_limited')
    if _is_other_account(phone):
        # registered customer ka order-OTP na bigde (generate_otp purani OTP mita deta hai) aur unhein spam na ho
        return _err('This phone number already has an account with us. Please log in to place your order.', 403,
                    code='phone_registered')
    if not cache.add(f'guest_otp_cd:{phone}', 1, OTP_RESEND_SECONDS):
        return _err(f'Please wait {OTP_RESEND_SECONDS} seconds before requesting again.', 429, code='wait',
                    resend_after=OTP_RESEND_SECONDS)
    try:
        otp = CustomerOTP.generate_otp(
            phone=phone, purpose='order', customer_name=_s(d, 'name', 100) or 'Guest', customer_email='',
            ip_address=ip, user_agent=request.META.get('HTTP_USER_AGENT', '')[:500])
    except Exception as exc:                            # 15 minute mein 3 se zyada (model ki hadd)
        cache.delete(f'guest_otp_cd:{phone}')
        logger.warning('guest otp not created (%s): %s', phone, exc)
        return _err('Too many OTP requests. Please try again in 15 minutes.', 429, code='otp_limit')

    sent, err = whatsapp_otp.send_otp(phone, otp.otp_code)
    if not sent:
        cache.delete(f'guest_otp_cd:{phone}')
        logger.warning('guest otp whatsapp failed (%s): %s', phone, err)
        return _err('We could not send the OTP on WhatsApp. Please check the number or try again shortly.', 502,
                    code='otp_send_failed')
    otp.is_sent_to_customer = True
    otp.sent_at = now()
    otp.send_method = 'whatsapp'
    otp.save(update_fields=['is_sent_to_customer', 'sent_at', 'send_method'])
    return JsonResponse({'ok': True, 'channel': 'whatsapp', 'message': 'OTP sent on WhatsApp.',
                         'expires_in': OTP_VALID_SECONDS, 'resend_after': OTP_RESEND_SECONDS})


@csrf_exempt
@require_http_methods(['POST'])
@_no_store
def api_guest_otp_verify(request):
    d = _data(request)
    phone = _phone_from(d)
    if phone is None:
        return _err('Enter a valid phone number (03XXXXXXXXX)', code='phone')
    code = _s(d, 'code', 6) or _s(d, 'otp_code', 6)
    if not (code.isdigit() and len(code) == 6):
        return _err('Enter the 6-digit OTP', code='bad_code')
    blocked = _blocked_response(phone)
    if blocked is not None:
        return blocked
    ip = get_client_ip(request) or ''
    if _rate_hit(f'guest_otp_ver_ip:{ip}', 30, 3600) or _rate_hit(f'guest_otp_ver_phone:{phone}', 15, 3600):
        return _err('Too many attempts. Please try again in a little while.', 429, code='rate_limited')
    if _is_other_account(phone):
        return _err('This phone number already has an account with us. Please log in to place your order.', 403,
                    code='phone_registered')
    ok, _otp, msg = CustomerOTP.find_and_verify(phone=phone, code=code, purpose='order')
    if not ok:
        return _err(msg, 400, code='bad_code')
    return JsonResponse({'ok': True, 'verified': True, 'otp_token': _make_otp_token(phone),
                         'valid_minutes': OTP_TOKEN_SECONDS // 60})


# ---------------------------------------------------------------- GET guest/track/<token>/

def _delivery_code(order, di):
    """Rider ka 4 digit delivery code: switch ON ho aur rider ka order chal raha ho tab (guest ke paas login nahi, link hi raasta hai)."""
    try:
        from ..shop_flags import shop_flag
        if not shop_flag('rider_delivery_otp_required'):
            return ''
        if di is None or di.status not in ('assigned', 'picked_up', 'in_transit') or order.status != 'ready':
            return ''
        from . import delivery_otp
        return delivery_otp.code_for(order)
    except Exception:
        logger.exception('guest track: delivery code failed (order %s)', getattr(order, 'pk', None))
        return ''


def _track_payload(order):
    """Public jawab: sirf zaroori. Poora phone / address nahi (link kisi aur ke haath lage to bhi masla na ho)."""
    di = _delivery_of(order)
    stage = _stage(order, di)
    prof = store_orders.get_store_profile(order.vendor_id) if order.vendor_id else None
    steps, current = _timeline(order, di, stage, prof)
    rider = _rider_json(order, di) if stage in ('rider_assigned', 'on_way') else None
    items = list(order.items.select_related('product'))
    return {
        'ok': True, 'order_no': order.order_no, 'status': _display_status(order), 'stage': stage,
        'delivery_code': _delivery_code(order, di),
        'stage_label': STAGE_LABEL.get(stage, stage), 'timeline': steps, 'current_step': current,
        'active': order.status in ACTIVE_STATUSES,
        'eta': _eta(prof, order),
        'store': {'name': prof.business_name} if prof else None,
        'rider': ({'name': rider['name'], 'phone': rider['phone']} if rider else None),
        'items_count': sum(int(i.qty) for i in items),
        'total': _f(store_orders.order_payable_total(order)), 'currency': CURRENCY,
        'payment_method': 'cod',
    }


@csrf_exempt
@require_http_methods(['GET'])
@gzip_page
def api_guest_track(request, token):
    ip = get_client_ip(request) or ''
    if _rate_hit(f'guest_track_ip:{ip}', 120, 60):
        return _secure(_err('Too many requests. Please wait a moment.', 429, code='rate_limited'))
    order = _order_from_token(token)
    if order is None:
        return _secure(_err('This tracking link is not valid or has expired.', 404, code='not_found'))
    return _secure(JsonResponse(_track_payload(order)))


# ---------------------------------------------------------------- GET shop/track/g/<token>/  (saaf page)

_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Track your order</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#f4f5f7;color:#1a1a1a}
.w{max-width:480px;margin:0 auto;padding:16px}
.c{background:#fff;border-radius:12px;padding:16px;margin-bottom:12px;box-shadow:0 1px 3px #0001}
h1{font-size:20px;margin:0 0 4px}.m{color:#666;font-size:14px}
.s{display:flex;gap:12px;align-items:flex-start;padding:8px 0}
.d{width:14px;height:14px;border-radius:50%;background:#ccc;margin-top:3px;flex:none}
.s.done .d{background:#2e9d5b}.s.cur .d{box-shadow:0 0 0 4px #2e9d5b33}.s.cur b{color:#2e9d5b}
a.b{display:inline-block;background:#2e9d5b;color:#fff;padding:10px 16px;border-radius:8px;text-decoration:none}
</style></head><body><div class="w">
<div class="c"><h1 id="t">Loading...</h1><div class="m" id="sub"></div></div>
<div class="c" id="tl"></div><div class="c" id="rd" style="display:none"></div>
<div class="m" style="text-align:center">Cash on Delivery</div></div>
<script>
const URL_="__API__";
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function load(){
 try{const r=await fetch(URL_,{cache:'no-store'});const d=await r.json();
 if(!d.ok){document.getElementById('t').textContent='Link not valid';document.getElementById('sub').textContent=d.message||'';return}
 document.getElementById('t').textContent='Order #'+d.order_no+' - '+d.stage_label;
 document.getElementById('sub').textContent=(d.store?d.store.name+' | ':'')+(d.eta?'ETA '+d.eta+' | ':'')+d.currency+' '+d.total;
 document.getElementById('tl').innerHTML=d.timeline.map(s=>'<div class="s '+(s.done?'done ':'')+(s.current?'cur':'')+'"><div class="d"></div><b>'+esc(s.label)+'</b></div>').join('');
 const rd=document.getElementById('rd');
 if(d.rider){rd.style.display='block';rd.innerHTML='<div><b>'+esc(d.rider.name)+'</b> is bringing your order</div>'+(d.rider.phone?'<p><a class="b" href="tel:'+esc(d.rider.phone)+'">Call rider</a></p>':'')+(d.delivery_code?'<p class=\"m\">Delivery code (tell the rider): <b style=\"font-size:20px\">'+esc(d.delivery_code)+'</b></p>':'')}else{rd.style.display='none'}
 if(!d.active)return;}catch(e){}
 setTimeout(load,15000)}
load();
</script></body></html>"""


@require_http_methods(['GET'])
def guest_track_page(request, token):
    api = f'/api/customer/guest/track/{html.escape(token, quote=True)}/'
    resp = HttpResponse(_PAGE.replace('__API__', api))
    resp['Cache-Control'] = 'no-store'
    resp['Referrer-Policy'] = 'no-referrer'
    return resp
