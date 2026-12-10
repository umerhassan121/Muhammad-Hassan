"""extras - Phase V-B (web parity Step 7): vendor menu + orders ke extras, JSON mein.

Web ka wahi logic reuse hota hai (naya hisaab nahi, koi migration nahi):
- Item schedule      -> item_schedule.py            (web: views_vendor_schedule)
- Menu quality       -> utils/menu_quality_rules.py (web: views_vendor_menu_quality)
- Product options    -> views_product_options.py ke limits + same models
- Disputes           -> disputes.py (disputes_for / submit_response)
- Order ka item      -> order_item_changes.py (remove / replace)
- Big vehicle        -> store_orders.py (propose / withdraw / assign / details)
- Busy (pause) mode  -> VendorProfile.paused_until (web: views_vendor_tools.vendor_pause)

Routes (urls_api.py): schedule/, menu-quality/, products/<id>/options/, disputes/, disputes/<id>/,
orders/<id>/items/, orders/<id>/big-vehicle/, pause/.
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone

from ...models import (
    BigVehicleOffer, OrderDispute, Product, ProductOption, ProductOptionGroup,
)
from ...shop_flags import shop_flag
from ...utils import menu_quality_rules as rules
from .. import disputes as dispute_logic
from .. import item_schedule as sched
from .. import order_item_changes as oic
from .. import store_orders
from ..views_product_options import MAX_GROUPS, MAX_OPTIONS, MAX_SUBGROUPS, _price
from ..views_vendor_tools import PAUSE_CHOICES
from .core import _data, _err, _media_url, vendor_api
from .dashboard import _money
from .order_detail import _detail_json, _fresh_order, _not_found, _owned_order

logger = logging.getLogger('app.customer.views_vendor_api')

MENU_QUALITY_MAX_ROWS = 500
DISPUTE_LIST_MAX = 100
_TRUE = ('1', 'true', 'yes', 'on', 'y', 't')


def _flag_off(name):
    """Web jaisa switch: band ho to 403 (menu mein bhi chhupa hota hai)."""
    if shop_flag(name):
        return None
    return _err('Ye hissa abhi band hai.', 403, code='flag_off')


def _truthy(v):
    return v is True or str(v).strip().lower() in _TRUE


def _iso(dt):
    return dt.isoformat() if dt else ''


# =====================================================================
# Item schedule
# =====================================================================
def _schedule_row(p, now_local):
    s = getattr(p, 'schedule', None)
    return {
        'id': p.pk,
        'name': p.name,
        'category': p.category.name if p.category_id else '',
        'image': _media_url(p.image),
        'has_schedule': bool(s),
        'avail_from': s.avail_from.strftime('%H:%M') if s and s.avail_from else '',
        'avail_to': s.avail_to.strftime('%H:%M') if s and s.avail_to else '',
        'days': sorted(sched.parse_days(s.days)) if s else [],
        'text': sched.describe(s) if s else '',
        'off_now': bool(s) and not sched.is_available_at(s, now_local),
    }


def _schedule_payload(profile):
    now_local = timezone.localtime()
    rows = [_schedule_row(p, now_local) for p in
            Product.objects.filter(vendor=profile.vendor, approval_status='approved')
            .select_related('category', 'schedule').order_by('category__name', 'name')]
    return {'ok': True, 'items': rows, 'day_names': sched.DAY_NAMES,
            'scheduled': sum(1 for r in rows if r['has_schedule']), 'total': len(rows)}


@vendor_api(['GET', 'POST'])
def api_item_schedule(request, profile):
    """GET: approved items + unka schedule. POST {product_id, avail_from 'HH:MM', avail_to, days:[0-6], clear?}."""
    off = _flag_off('vendor_can_add_products')
    if off:
        return off
    if request.method == 'GET':
        return JsonResponse(_schedule_payload(profile))
    d = _data(request)
    try:
        pid = int(d.get('product_id'))
    except (TypeError, ValueError):
        return _err('Item chunein.', 400, code='bad_product')
    product = Product.objects.filter(pk=pid, vendor=profile.vendor, approval_status='approved').first()
    if product is None:
        return _err('Item nahi mila.', 404, code='not_found')
    days = d.get('days') or []
    if not isinstance(days, (list, tuple)):
        days = str(days).split(',')
    try:
        if _truthy(d.get('clear')):
            sched.save_schedule(product, None, None, [])
            msg = f'"{product.name}" ka schedule hata diya (ab poora din available).'
        else:
            result = sched.save_schedule(product, sched.parse_time(d.get('avail_from')),
                                         sched.parse_time(d.get('avail_to')), days)
            msg = (f'"{product.name}" ka schedule save ho gaya.' if result == 'saved'
                   else f'"{product.name}": schedule nahi, poora din available.')
    except ValueError as exc:
        return _err(str(exc), 400, code='bad_schedule')
    except Exception:
        logger.exception('vendor api item schedule save failed (product=%s)', product.pk)
        return _err('Kuch masla aa gaya. Dobara koshish karein.', 500)
    product = (Product.objects.filter(pk=product.pk).select_related('category', 'schedule').first())
    return JsonResponse({'ok': True, 'message': msg, 'item': _schedule_row(product, timezone.localtime())})


# =====================================================================
# Menu quality
# =====================================================================
@vendor_api(['GET'])
def api_menu_quality(request, profile):
    """Score + kamzor items (sab se kamzor pehle). Hisaab web wala hi (photo / description / naam)."""
    qs = (Product.objects.filter(vendor=profile.vendor).exclude(approval_status='rejected')
          .select_related('category').order_by('name'))
    checked = []
    for p in qs:
        res = rules.item_check(p.name, p.description, bool(p.image))
        checked.append({'product': p, **res})
    summary = rules.summarize(checked)
    if summary['score'] is not None:
        summary['label'], summary['tone'] = rules.label(summary['score'])
    weak = sorted((c for c in checked if c['issues']), key=lambda c: (c['score'], c['product'].name.lower()))
    items = [{'id': c['product'].pk, 'name': c['product'].name,
              'category': c['product'].category.name if c['product'].category_id else '',
              'image': _media_url(c['product'].image), 'score': c['score'], 'issues': c['issues'],
              'issue_text': [rules.ISSUE_TEXT[i] for i in c['issues']]}
             for c in weak[:MENU_QUALITY_MAX_ROWS]]
    return JsonResponse({'ok': True, 'summary': summary, 'items': items,
                         'weights': {'photo': rules.W_PHOTO, 'desc': rules.W_DESC, 'name': rules.W_NAME}})


# =====================================================================
# Product options
# =====================================================================
def _group_json(g, with_children=True):
    opts = []
    for o in g.options.all():
        row = {'id': o.pk, 'name': o.name, 'extra_price': _money(o.extra_price),
               'is_available': bool(o.is_available)}
        if with_children:
            row['child_groups'] = [_group_json(c, with_children=False) for c in o.child_groups.all()]
        opts.append(row)
    return {'id': g.pk, 'name': g.name, 'kind': g.kind, 'is_required': bool(g.is_required),
            'max_select': g.max_select, 'options': opts}


def _options_payload(product):
    groups = (product.option_groups.filter(parent_option__isnull=True)
              .prefetch_related('options', 'options__child_groups', 'options__child_groups__options'))
    return {'ok': True, 'product': {'id': product.pk, 'name': product.name},
            'groups': [_group_json(g) for g in groups],
            'limits': {'groups': MAX_GROUPS, 'subgroups': MAX_SUBGROUPS, 'options': MAX_OPTIONS}}


def _opt_err(msg, code='bad_option'):
    return _err(msg, 400, code=code)


@vendor_api(['GET', 'POST'])
def api_product_options(request, profile, pk):
    """GET: groups + options. POST {action: add_group|delete_group|add_option|delete_option|toggle_option, ...}."""
    product = Product.objects.filter(pk=pk, vendor=profile.vendor).first()
    if product is None:
        return _err('Product nahi mila.', 404, code='not_found')
    if request.method == 'GET':
        return JsonResponse(_options_payload(product))
    d = _data(request)
    action = str(d.get('action') or '')
    msg = ''
    try:
        with transaction.atomic():
            if action == 'add_group':
                name = str(d.get('name') or '').strip()[:60]
                if not name:
                    return _opt_err('Group ka naam likhein (jaise Size).')
                parent = None
                if d.get('parent_option_id'):
                    parent = ProductOption.objects.filter(
                        pk=d.get('parent_option_id'), group__product=product,
                        group__parent_option__isnull=True).first()
                    if parent is None:
                        return _err('Option nahi mila.', 404, code='not_found')
                    if product.option_groups.filter(parent_option__isnull=False).count() >= MAX_SUBGROUPS:
                        return _opt_err(f'Ek product par zyada se zyada {MAX_SUBGROUPS} sub-choice groups.')
                elif product.option_groups.filter(parent_option__isnull=True).count() >= MAX_GROUPS:
                    return _opt_err(f'Ek product par zyada se zyada {MAX_GROUPS} groups.')
                kind = d.get('kind') if d.get('kind') in ('single', 'multiple') else 'single'
                try:
                    max_select = max(0, min(int(d.get('max_select') or 0), 50))
                except (TypeError, ValueError):
                    max_select = 0
                ProductOptionGroup.objects.create(
                    product=product, name=name, kind=kind, is_required=_truthy(d.get('is_required')),
                    max_select=max_select if kind == 'multiple' else 0,
                    sort_order=product.option_groups.filter(parent_option=parent).count(),
                    parent_option=parent)
                msg = f'Group "{name}" ban gaya. Ab is mein options jodein.'
            elif action in ('delete_group', 'add_option'):
                group = ProductOptionGroup.objects.filter(pk=d.get('group_id'), product=product).first()
                if group is None:
                    return _err('Group nahi mila.', 404, code='not_found')
                if action == 'delete_group':
                    group.delete()
                    msg = 'Group hata diya.'
                else:
                    name = str(d.get('name') or '').strip()[:60]
                    price = _price(str(d.get('extra_price') if d.get('extra_price') is not None else ''))
                    if not name:
                        return _opt_err('Option ka naam likhein.')
                    if price is None:
                        return _opt_err('Extra price theek nahi (0 se 99999.99).')
                    if group.options.count() >= MAX_OPTIONS:
                        return _opt_err(f'Ek group mein zyada se zyada {MAX_OPTIONS} options.')
                    ProductOption.objects.create(group=group, name=name, extra_price=price,
                                                 sort_order=group.options.count())
                    msg = f'"{name}" jud gaya.'
            elif action in ('delete_option', 'toggle_option'):
                option = ProductOption.objects.filter(pk=d.get('option_id'), group__product=product).first()
                if option is None:
                    return _err('Option nahi mila.', 404, code='not_found')
                if action == 'delete_option':
                    option.delete()
                    msg = 'Option hata diya.'
                else:
                    option.is_available = not option.is_available
                    option.save(update_fields=['is_available'])
                    msg = (f'"{option.name}" dobara available.' if option.is_available
                           else f'"{option.name}" khatam mark ho gaya.')
            else:
                return _opt_err('Galat action.', 'bad_action')
    except Exception:
        logger.exception('vendor api product options error')
        return _err('Kuch masla aa gaya. Dobara koshish karein.', 500)
    out = _options_payload(product)
    out['message'] = msg
    return JsonResponse(out)


# =====================================================================
# Disputes
# =====================================================================
def _dispute_row(dp):
    return {
        'id': dp.pk,
        'order_id': dp.sale_order_id,
        'order_no': dp.sale_order.order_no,
        'customer': dispute_logic.short_name(dp.customer),
        'reason': dp.reason,
        'reason_label': dp.get_reason_display(),
        'status': dp.status,
        'status_label': dp.get_status_display(),
        'is_open': bool(dp.is_open),
        'responded': bool(dp.vendor_responded_at),
        'needs_response': bool(dp.is_open and not dp.vendor_responded_at),
        'created_at': _iso(dp.created_at),
    }


def _dispute_detail_json(dp):
    out = _dispute_row(dp)
    order = dp.sale_order
    out.update({
        'description': dp.description or '',
        'photo': _media_url(dp.photo),
        'my_response': dp.vendor_response or '',
        'my_photo': _media_url(dp.vendor_photo),
        'responded_at': _iso(dp.vendor_responded_at),
        'resolution': dp.resolution or '',
        'resolution_label': dp.get_resolution_display() if dp.resolution else '',
        'refund_amount': _money(dp.refund_amount),
        'admin_note': dp.admin_note or '',
        'order_total': _money(store_orders.order_payable_total(order)),
        'items': [{'name': (i.product.name if i.product_id else ''), 'qty': float(i.qty or 0),
                   'total': _money(i.total_amt)} for i in order.items.select_related('product')],
        'max_chars': dispute_logic.RESPONSE_MAX_CHARS,
    })
    return out


@vendor_api(['GET'])
def api_disputes(request, profile):
    """GET ?tab=open|closed -> list + pending (jawab baqi) ginti."""
    tab = request.GET.get('tab', 'open')
    if tab not in ('open', 'closed'):
        tab = 'open'
    base = dispute_logic.disputes_for('vendor', profile.vendor)
    qs = (base.filter(status__in=('open', 'under_review')) if tab == 'open'
          else base.filter(status__in=('resolved', 'rejected')))
    rows = [_dispute_row(dp) for dp in qs[:DISPUTE_LIST_MAX]]
    return JsonResponse({
        'ok': True, 'tab': tab, 'items': rows,
        'pending': dispute_logic.needs_response_count('vendor', profile.vendor),
        'counts': {'open': base.filter(status__in=('open', 'under_review')).count(),
                   'closed': base.filter(status__in=('resolved', 'rejected')).count()},
    })


@vendor_api(['GET', 'POST'])
def api_dispute_detail(request, profile, pk):
    """GET: detail. POST {response, photo(file, optional)}: vendor ka jawab (ek hi dafa)."""
    dp = dispute_logic.disputes_for('vendor', profile.vendor).filter(pk=pk).first()
    if dp is None:
        return _err('Dispute nahi mila.', 404, code='not_found')
    if request.method == 'POST':
        d = _data(request)
        try:
            dispute_logic.submit_response(dp, 'vendor', d.get('response', ''), request.FILES.get('photo'))
        except dispute_logic.DisputeError as exc:
            return _err(str(exc), 400, code='dispute')
        dp = dispute_logic.disputes_for('vendor', profile.vendor).get(pk=pk)
        return JsonResponse({'ok': True, 'message': 'Aap ka jawab bhej diya gaya.',
                             'dispute': _dispute_detail_json(dp)})
    return JsonResponse({'ok': True, 'dispute': _dispute_detail_json(dp)})


# =====================================================================
# Order ka item badalna / hatana
# =====================================================================
def _items_payload(profile, order):
    editable = order.status in oic.EDITABLE_STATUSES
    items = []
    for it in order.items.select_related('product'):
        items.append({
            'id': it.pk, 'name': it.product.name if it.product_id else '', 'qty': float(it.qty or 0),
            'price': _money(it.price), 'total': _money(it.total_amt),
            'candidates': oic.candidates(it) if (editable and it.product_id) else [],
        })
    return {'ok': True, 'editable': editable, 'order_no': order.order_no, 'items': items,
            'can_remove': editable and len(items) > 1}


@vendor_api(['GET', 'POST'])
def api_order_items(request, profile, pk):
    """GET: items + replace ke mashware. POST {item_id, change: replace|remove, product_id}."""
    off = _flag_off('vendor_can_manage_orders')
    if off:
        return off
    order = _owned_order(profile, pk)
    if order is None:
        return _not_found()
    if request.method == 'GET':
        return JsonResponse(_items_payload(profile, order))
    d = _data(request)
    try:
        item_id = int(d.get('item_id'))
        change = str(d.get('change') or '')
        if change == 'remove':
            oic.remove_item(order, item_id, profile.vendor, profile.user)
            msg = f'Order #{order.order_no} se item hata diya. Customer ko bata diya gaya.'
        elif change == 'replace':
            oic.replace_item(order, item_id, int(d.get('product_id')), profile.vendor, profile.user)
            msg = f'Order #{order.order_no} mein item badal diya. Customer ko bata diya gaya.'
        else:
            raise oic.OrderChangeError('Badalna ya hatana chunein.')
    except (TypeError, ValueError):
        return _err('Item aur uski jagah wala product chunein.', 400, code='bad_item')
    except oic.OrderChangeError as exc:
        return _err(str(exc), 409, code='conflict')
    fresh = _fresh_order(pk, profile.vendor)
    return JsonResponse({'ok': True, 'message': msg, 'order': _detail_json(profile, fresh),
                         'items': _items_payload(profile, fresh)})


# =====================================================================
# Big vehicle (bari gari)
# =====================================================================
def _bv_json(profile, order):
    state = getattr(order, 'big_vehicle_state', '') or ''
    status_ok = order.status in ('confirmed', 'processing')
    deadline = store_orders.big_vehicle_deadline(order)
    drv = order.big_vehicle_driver if order.big_vehicle_driver_id else None
    lat, lng = profile.latitude, profile.longitude
    offers = list(BigVehicleOffer.objects.filter(order=order).order_by('-proposed_at', '-id')[:10])
    used = BigVehicleOffer.objects.filter(order=order).count()
    can_assign = (state == 'approved' and order.status in oic.EDITABLE_STATUSES + ('ready',)
                  and not (drv and order.big_vehicle_driver_state == 'accepted'))
    return {
        'order_id': order.pk, 'order_no': order.order_no, 'order_status': order.status,
        'state': state,
        'type': order.big_vehicle_type or '', 'fee': _money(order.big_vehicle_fee),
        'note': order.big_vehicle_note or '',
        'vehicle_no': order.vehicle_no or '', 'driver_phone': order.big_vehicle_driver_phone or '',
        'driver': ({'id': drv.pk, 'name': drv.name, 'phone': drv.phone,
                    'state': order.big_vehicle_driver_state} if drv else None),
        'proposed_at': _iso(order.big_vehicle_proposed_at),
        'deadline': _iso(deadline),
        'offers_used': used, 'offers_max': store_orders.big_vehicle_max_offers(),
        'max_fee': _money(store_orders.big_vehicle_max_fee()),
        'can_propose': bool(status_ok and state != 'approved'
                            and used < store_orders.big_vehicle_max_offers()),
        'can_withdraw': state == 'proposed',
        'can_assign_driver': bool(can_assign),
        'can_details': state == 'approved',
        'history': [{'type': o.vehicle_type, 'fee': _money(o.fee), 'outcome': o.outcome,
                     'outcome_label': o.get_outcome_display(), 'at': _iso(o.proposed_at)} for o in offers],
    }


def _bv_payload(profile, order, with_drivers=True):
    out = {'ok': True, 'big_vehicle': _bv_json(profile, order)}
    if with_drivers:
        out['drivers'] = store_orders.big_vehicle_choices(profile.latitude, profile.longitude)
    return out


@vendor_api(['GET', 'POST'])
def api_big_vehicle(request, profile, pk):
    """GET: halat + gariyon ki list. POST {intent: propose|rider|driver|details, ...}.

    propose: vehicle_type, fee, note?, driver_id?   rider: kiraya wapas (rider se jayega)
    driver: driver_id (khali = manual)               details: vehicle_no, driver_phone
    """
    off = _flag_off('vendor_can_manage_orders')
    if off:
        return off
    if request.method == 'GET':
        order = _owned_order(profile, pk)
        if order is None:
            return _not_found()
        return JsonResponse(_bv_payload(profile, order))
    d = _data(request)
    intent = str(d.get('intent') or 'propose')
    try:
        with transaction.atomic():
            order = _owned_order(profile, pk, lock=True)
            if order is None:
                return _not_found()
            if intent == 'rider':
                store_orders.withdraw_big_vehicle(order)
                msg = f'Order #{order.order_no}: gari ka kiraya wapas le liya. Ab Ready karein, rider le jayega.'
            elif intent == 'driver':
                store_orders.assign_big_vehicle_driver(order, d.get('driver_id'))
                msg = f'Order #{order.order_no}: gari badal di.'
            elif intent == 'details':
                store_orders.update_big_vehicle_details(
                    order, vehicle_no=str(d.get('vehicle_no') or ''), driver_phone=str(d.get('driver_phone') or ''))
                msg = f'Order #{order.order_no}: gari ki tafseel save ho gayi.'
            elif intent == 'propose':
                store_orders.propose_big_vehicle(
                    order, vtype=str(d.get('vehicle_type') or ''), fee=d.get('fee'),
                    note=str(d.get('note') or ''), user=profile.user, driver_id=d.get('driver_id'))
                msg = f'Order #{order.order_no}: kiraya customer ko bhej diya. Un ki manzoori ka intezar hai.'
            else:
                return _err('Galat intent.', 400, code='bad_intent')
    except store_orders.OrderActionError as exc:
        return _err(str(exc), 409, code='conflict')
    except Exception:
        logger.exception('vendor api big vehicle error')
        return _err('Kiraya save nahi ho saka. Dobara koshish karein.', 500)
    fresh = _fresh_order(pk, profile.vendor)
    out = _bv_payload(profile, fresh)
    out['message'] = msg
    out['order'] = _detail_json(profile, fresh)
    return JsonResponse(out)


# =====================================================================
# Busy (pause) mode
# =====================================================================
def _pause_json(profile):
    return {'paused': bool(profile.is_paused), 'until': _iso(profile.paused_until) if profile.is_paused else '',
            'until_text': profile.paused_until_text if profile.is_paused else '',
            'choices': list(PAUSE_CHOICES)}


@vendor_api(['GET', 'POST'])
def api_pause(request, profile):
    """GET: busy mode ki halat. POST {minutes: 0 | 15 | 30 | 60 | 120}: 0 = busy mode band."""
    if request.method == 'GET':
        return JsonResponse(dict(_pause_json(profile), ok=True))
    d = _data(request)
    try:
        minutes = int(d.get('minutes', -1))
    except (TypeError, ValueError):
        minutes = -1
    if minutes == 0:
        profile.paused_until = None
        profile.save(update_fields=['paused_until'])
        msg = 'Busy mode band. Customers ab order kar sakte hain.'
    elif minutes in PAUSE_CHOICES:
        profile.paused_until = timezone.now() + timedelta(minutes=minutes)
        profile.save(update_fields=['paused_until'])
        msg = f'Busy mode: naye orders {minutes} minute ke liye ruk gaye ({profile.paused_until_text} par khud khul jayega).'
        try:
            from ..vendor_access import notify_users
            from ...models import Notification
            for target in notify_users(profile):
                if target.pk != profile.user.pk:
                    Notification.notify(
                        'store_paused', target,
                        {'reason': f'{profile.user.get_full_name() or profile.user.username} ne {minutes} minute ka busy mode '
                                   f'on kiya. Naye orders {profile.paused_until_text} par dobara shuru.'},
                        link='/shop/vendor/orders/')
        except Exception:
            logger.warning('vendor api pause notify failed', exc_info=True)
    else:
        return _err('Waqt galat hai.', 400, code='bad_minutes')
    return JsonResponse(dict(_pause_json(profile), ok=True, message=msg))
