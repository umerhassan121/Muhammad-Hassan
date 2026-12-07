"""SaleOrder ke status badalne ke qaide (Django ka koi import nahi - seedha test ho sakte hain).

Staff ke quick-status buttons (sale_order_quick_status) sirf in raston se status badal sakte hain.
'invoiced' yahan se kabhi set nahi hota: wo sirf tab hota hai jab invoice (Sale) ban jaye.
"""

# purana status -> wo status jin par ja sakta hai
ALLOWED_QUICK = {
    'pending': {'confirmed', 'cancelled'},
    'confirmed': {'processing', 'ready', 'cancelled'},
    'processing': {'ready', 'cancelled'},
    'ready': {'partially_delivered', 'delivered', 'cancelled'},
    'partially_delivered': {'delivered', 'cancelled'},
    'delivered': {'cancelled'},          # invoice na bana ho to cancel ka button pehle se UI mein hai
    'invoiced': set(),
    'cancelled': set(),
}


def can_quick_change(old, new):
    """True agar staff ka quick button order ko old se new status par le ja sakta hai."""
    return new in ALLOWED_QUICK.get(old, set())


def quick_change_error(old, new, old_label=None, new_label=None):
    """Na-mumkin badlav ka saaf message (ya None agar badlav theek hai)."""
    if can_quick_change(old, new):
        return None
    old_label = old_label or old
    new_label = new_label or new
    if new == 'invoiced':
        return "Order ko 'Invoiced' sirf Convert to Invoice se kiya ja sakta hai."
    if old in ('invoiced', 'cancelled'):
        return f"Order '{old_label}' ho chuka hai, ab iska status nahi badal sakta."
    return f"Order '{old_label}' se seedha '{new_label}' nahi ho sakta."
