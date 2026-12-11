"""Wallet, top-up, gift card, points, Pro. Paise ka sara hisaab web wale functions se, server par."""
from django.core.cache import cache
from django.db import transaction

from ..models import Customer, ProMembership, WalletTransaction
from ..shop_flags import shop_flag
from . import offers, referrals, wallet_funds
from .views_customer_api import _data, _err, _s, customer_api
from .views_customer_orders import _ok


def _state(customer):
    funds = wallet_funds.wallet_context(customer)
    loyalty = offers.loyalty_settings()
    pro = offers.pro_settings()
    wallet = shop_flag('shop_wallet_enabled')
    return {
        'wallet_on': wallet,
        'referral': (referrals.ensure_code(customer) or '') if referrals.enabled() else '',
        'balance': float(offers.wallet_balance(customer)),
        'history': [{'amount': float(t.amount), 'text': t.note or t.kind}
                    for t in WalletTransaction.objects.filter(customer=customer)[:20]],
        'funds_on': bool(funds and wallet and shop_flag('shop_gift_cards_enabled')),
        'payment': '\n'.join(f'{k}: {v}' for k, v in funds['payment'].items()) if funds else '',
        'requests': [f'{r.kind}: Rs. {r.amount:,.0f} ({r.status})' for r in funds['requests']] if funds else [],
        'cards': [f'{g.code} - Rs. {g.amount:,.0f}' for g in funds['cards']] if funds else [],
        'points': offers.points_balance(customer) if loyalty['enabled'] else None,
        'pro_on': pro['enabled'], 'pro_price': float(pro['price']), 'pro_days': pro['days'],
        'pro_active': bool(offers.active_pro(customer)),
        'pro_pending': ProMembership.objects.filter(customer=customer, status='pending').exists(),
    }


def _act(customer, action, d):
    """-> error message ya ''."""
    wallet = shop_flag('shop_wallet_enabled')
    gifts = wallet and shop_flag('shop_gift_cards_enabled')
    if action in ('topup', 'gift') and gifts:
        return wallet_funds.create_request(
            customer, action, wallet_funds.parse_amount(_s(d, 'amount', 12)), _s(d, 'method', 20),
            _s(d, 'reference', 80), _s(d, 'recipient_name', 100))[1]
    if action == 'redeem' and gifts:
        ok, msg = wallet_funds.redeem(customer, _s(d, 'code', 40))
        return '' if ok else msg
    if action == 'points':
        ok, msg = offers.redeem_points(customer, offers.points_balance(customer))
        return '' if ok else msg
    cfg = offers.pro_settings()
    if action == 'pro_request' and cfg['enabled']:
        with transaction.atomic():
            Customer.objects.select_for_update().get(pk=customer.pk)
            ProMembership.objects.get_or_create(customer=customer, status='pending',
                                                defaults={'amount': cfg['price']})
        return ''
    if action == 'pro_buy' and cfg['enabled'] and wallet and cfg['price'] > 0:
        with transaction.atomic():
            Customer.objects.select_for_update().get(pk=customer.pk)
            if offers.active_pro(customer):
                return 'Pro is already active.'
            if offers.wallet_balance(customer) < cfg['price']:
                return 'Not enough wallet balance.'
            member = (ProMembership.objects.filter(customer=customer, status='pending').first()
                      or ProMembership(customer=customer, status='pending'))
            member.amount = cfg['price']
            member.note = 'Paid from wallet'
            member.activate(cfg['days'])
            WalletTransaction.objects.create(customer=customer, amount=-cfg['price'], kind='pro',
                                             note=f"Pro {cfg['days']} days")
        return ''
    return 'This is not available right now.'


@customer_api(['GET', 'POST'])
def api_wallet(request, profile):
    customer = profile.customer
    if request.method == 'POST':
        d = _data(request)
        key = f"wallet:{customer.pk}:{_s(d, 'key', 40)}"
        if not _s(d, 'key', 40) or not cache.add(key, 1, 600):
            return _err('This request has already been submitted.', 409)
        error = _act(customer, _s(d, 'action', 20), d)
        if error:
            return _err(error, 409)
    return _ok({'wallet': _state(customer)})
