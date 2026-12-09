"""Salesman Step 5: chhote salesman orders ka auto-approve (Settings > Salesman, shuru mein OFF).

  qualifies(enabled, max_amount, total)   pure: kya ye order auto-approve ho sakta hai?
  read_settings()                         (enabled, max_amount) SystemSetting se; galat / khali ho to (False, 0)
  try_auto_approve(order_id)              True agar order khud manzoor ho gaya, warna False (order Pending rehta hai)

try_auto_approve kabhi exception nahi uthata: order pehle hi ban chuka hai, aur koi bhi masla (stock, credit,
setting) ka matlab sirf itna hai ke admin ko haath se manzoor karna hoga.
approve_order(auto=True) stock aur credit dobara check karta hai.
"""
import logging
from decimal import Decimal, InvalidOperation

logger = logging.getLogger(__name__)

ENABLED_KEY = 'salesman_auto_approve'
MAX_KEY = 'salesman_auto_approve_max'
ZERO = Decimal('0')


def _dec(value):
    try:
        return Decimal(str(value).strip()) if value not in (None, '') else ZERO
    except (InvalidOperation, ValueError):
        return ZERO


def qualifies(enabled, max_amount, total):
    """Setting ON, hadd 0 se zyada, aur order ki raqam hadd ke andar (barabar bhi theek). Pure."""
    max_amount, total = _dec(max_amount), _dec(total)
    return bool(enabled) and max_amount > 0 and 0 < total <= max_amount


def read_settings():
    from ..models import SystemSetting
    enabled = SystemSetting.get_bool(ENABLED_KEY, False)
    return enabled, _dec(SystemSetting.get_value(MAX_KEY, '0'))


def try_auto_approve(order_id):
    from ..models import SaleOrder
    from .order_approval import ApprovalError, approve_order
    try:
        enabled, max_amount = read_settings()
        if not (enabled and max_amount > 0):
            return False
        order = SaleOrder.objects.get(pk=order_id)
        if order.order_source != 'salesman' or order.status != 'pending':
            return False
        if not qualifies(enabled, max_amount, order.total_after_discount()):
            return False
        approve_order(order, None, auto=True, limit=max_amount)
        return True
    except ApprovalError as exc:
        logger.info('salesman auto-approve skipped (order %s): %s', order_id, exc)
        return False
    except Exception:
        logger.exception('salesman auto-approve failed (order %s)', order_id)
        return False
