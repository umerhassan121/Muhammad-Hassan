"""Step 9 (Part 1): Support tickets. Logic web wali `vendor_support.py` hi hai. Koi migration nahi."""
import logging

from django.http import JsonResponse

from ...shop_flags import shop_flag
from .. import vendor_support as logic
from .core import _data, _err, vendor_api
from .marketing import _once

logger = logging.getLogger(__name__)


def _off():
    if shop_flag('vendor_support_enabled'):
        return None
    return _err('Support tickets are currently unavailable.', 403, code='flag_off')


def _ticket(t):
    return {'id': t.pk, 'number': t.number, 'subject': t.subject, 'status': t.status,
            'closed': bool(t.is_closed), 'unread': bool(t.vendor_unread),
            'updated': t.updated_at.isoformat()}


@vendor_api(['GET', 'POST'])
def api_support(request, profile):
    from ...models import SupportTicket
    off = _off()
    if off:
        return off
    if request.method == 'POST':
        d = _data(request)
        if not _once(profile, 'ticket', d.get('request_key')):
            return _err('This ticket has already been sent. Please refresh the list.', 409, code='duplicate')
        try:
            t = logic.create_ticket(profile, profile.user, d.get('subject'), d.get('category'), d.get('body'))
        except logic.SupportError as exc:
            return _err(str(exc), 400)
        return JsonResponse({'ok': True, 'id': t.pk, 'message': f'Ticket {t.number} sent.'})
    return JsonResponse({
        'ok': True,
        'tickets': [_ticket(t) for t in profile.support_tickets.all()[:50]],
        'categories': [{'key': k, 'label': str(v)} for k, v in SupportTicket.CATEGORY_CHOICES],
    })


@vendor_api(['GET', 'POST'])
def api_support_detail(request, profile, pk):
    off = _off()
    if off:
        return off
    t = profile.support_tickets.filter(pk=pk).first()
    if t is None:
        return _err('Ticket not found.', 404, code='not_found')
    if request.method == 'POST':
        d = _data(request)
        action = d.get('action')
        try:
            if action == 'reply':
                if not _once(profile, 'ticket_reply', d.get('request_key')):
                    return _err('This reply has already been sent.', 409, code='duplicate')
                logic.vendor_reply(t, profile.user, d.get('body'))
            elif action == 'close':
                logic.close_ticket(t)
            elif action == 'reopen':
                logic.reopen_ticket(t)
            else:
                return _err('Invalid action.', 400)
        except logic.SupportError as exc:
            return _err(str(exc), 400)
    else:
        logic.mark_seen(t)
    return JsonResponse({
        'ok': True, 'ticket': _ticket(t),
        'messages': [{'admin': m.is_admin, 'body': m.body, 'at': m.created_at.isoformat()}
                     for m in t.messages.all()],
    })
