"""
Guest order ke admin controls (ERP ke andar).

    POST orders/sale/<id>/guest-confirm/   "Call confirmed": awaiting_call hatata hai, notes mein record, aur vendor ko order ki notification
    POST orders/sale/<id>/guest-block/     is guest ka phone blacklist mein (aage guest order / OTP band). Order cancel nahi hota,
                                           wo alag "Cancel Order" button se.

Block hatane ke liye wahi purani blacklist screen: people/blocked/.
"""
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import now
from django.views.decorators.http import require_POST

from ..models import SaleOrder
from ..security.permissions import has_matrix_perm, perm_required
from ..utils.account_log import log_action
from ..utils.blacklist import block_identity
from . import guest_abuse
from .order_hold import notify_vendor_after_release, release_hold
from .views_guest_order import CALL_DONE, is_guest_order, needs_confirm_call

logger = logging.getLogger(__name__)


def _back(request, order):
    nxt = request.POST.get('next') or ''
    if nxt.startswith('/') and not nxt.startswith('//'):
        return redirect(nxt)
    return redirect('sale_order_detail', pk=order.pk)


@login_required
@perm_required('edit_sales', 'manage_orders')
@require_POST
def guest_order_confirm_call(request, pk):
    order = get_object_or_404(SaleOrder.objects.select_related('customer'), pk=pk)
    if not is_guest_order(order):
        messages.error(request, '❌ Ye guest order nahi hai.')
        return _back(request, order)
    if not needs_confirm_call(order):
        messages.info(request, 'Is order par confirmation call ka nishan nahi hai (ya pehle se confirm ho chuka).')
        return _back(request, order)
    stamp = now().strftime('%d %b %Y %H:%M')
    with transaction.atomic():
        order = SaleOrder.objects.select_for_update().get(pk=order.pk)
        if order.status == 'cancelled':          # cancel ho chuka order dobara vendor ko nahi jana chahiye
            release_hold(order)
            order.save(update_fields=['awaiting_call', 'call_confirmed_at', 'updated_at'])
            messages.info(request, f'Order {order.order_no} pehle se cancelled hai, vendor ko nahi bheja.')
            return _back(request, order)
        released = release_hold(order)          # asal hold hatao (purane notes wale order par False aata hai)
        order.notes = f'{(order.notes or "").rstrip()}\n{CALL_DONE} by {request.user.get_username()} on {stamp}'
        order.save(update_fields=['awaiting_call', 'call_confirmed_at', 'notes', 'updated_at'])
        if released:                            # purane notes wale order ko vendor pehle hi dekh chuka, dobara notification nahi
            notify_vendor_after_release(order.pk)   # commit ke baad: ab vendor ko order ki notification
    messages.success(request, f'✅ Order {order.order_no}: call confirm ho gayi, ab vendor ko order nazar aayega.')
    return _back(request, order)


@login_required
@perm_required('edit_customers')
@require_POST
def guest_order_block_phone(request, pk):
    order = get_object_or_404(SaleOrder.objects.select_related('customer'), pk=pk)
    if not is_guest_order(order):
        # registered / ERP customer ko yahan se block nahi karte (unka Suspend wala tareeqa alag hai)
        messages.error(request, '❌ Sirf guest customer ka number yahan se block hota hai.')
        return _back(request, order)
    reason = (request.POST.get('reason') or '').strip()[:255] or f'Guest order {order.order_no}'
    entry = block_identity('phone', order.customer.contact_number, reason=reason, source='guest',
                           source_ref=f'guest:{order.pk}', user=request.user)
    if entry is None:
        messages.error(request, '❌ Is order ke customer ka phone number theek nahi, block nahi ho saka.')
        return _back(request, order)
    logger.warning('Guest phone blocked (order %s) by %s. Reason: %s', order.order_no, request.user, reason)
    log_action('customer', order.customer_id, order.customer.name, 'block', reason=reason,
               detail=f'Guest phone, order {order.order_no}', user=request.user)
    messages.warning(request, f'🚫 {order.customer.contact_number} block ho gaya. Is number se guest order / OTP nahi chalega.')
    return _back(request, order)


# ---------------------------------------------------------------- abuse monitoring (Step 8)

@login_required
@perm_required('edit_customers', 'manage_orders')
def guest_abuse_report(request):
    """Pichle GUEST_ABUSE_DAYS din ke guest orders: har phone ka hisaab, "Shak wala" badge aur Block button."""
    rows = guest_abuse.phone_stats()
    only = request.GET.get('show', '')
    shown = [r for r in rows if r['suspect']] if only == 'suspect' else rows
    return render(request, 'orders/guest_abuse_report.html', {
        'rows': shown, 'summary': guest_abuse.summary(rows), 'show': only,
        'days': guest_abuse.window_days(), 'threshold': guest_abuse.suspect_threshold(),
        'can_block': has_matrix_perm(request.user, 'edit_customers'),
    })


@login_required
@perm_required('edit_customers')
@require_POST
def guest_abuse_block(request):
    """Report page ka Block button: sirf guest (GST-) customer ka phone block hota hai. Khud kabhi block nahi hota."""
    from ..models import Customer
    customer = get_object_or_404(Customer, pk=request.POST.get('customer_id') or 0)
    if not (customer.customer_code or '').startswith('GST-'):
        messages.error(request, '❌ Sirf guest customer ka number yahan se block hota hai.')
        return redirect('guest_abuse_report')
    reason = (request.POST.get('reason') or '').strip()[:255] or 'Guest abuse report'
    entry = block_identity('phone', customer.contact_number, reason=reason, source='guest',
                           source_ref=f'guest:cust:{customer.pk}', user=request.user)
    if entry is None:
        messages.error(request, '❌ Phone number theek nahi, block nahi ho saka.')
        return redirect('guest_abuse_report')
    logger.warning('Guest phone blocked from abuse report (customer %s) by %s. Reason: %s', customer.pk, request.user, reason)
    log_action('customer', customer.pk, customer.name, 'block', reason=reason,
               detail='Guest phone (abuse report)', user=request.user)
    messages.warning(request, f'🚫 {customer.contact_number} block ho gaya. Is number se guest order / OTP nahi chalega.')
    return redirect('guest_abuse_report')
