"""Django ke baghair: staff quick-status ke qaide (app/utils/order_status_rules.py).

Chalane ka tareeqa (project folder se):  python tests/test_order_status_rules_pure.py
"""
import importlib.util
import os

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'utils', 'order_status_rules.py')
_spec = importlib.util.spec_from_file_location('order_status_rules', _path)
r = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r)

# UI ke maujooda buttons chalte rahein
assert r.can_quick_change('pending', 'confirmed')
assert r.can_quick_change('confirmed', 'processing')
assert r.can_quick_change('processing', 'ready')
for st in ('pending', 'confirmed', 'processing', 'ready', 'partially_delivered', 'delivered'):
    assert r.can_quick_change(st, 'cancelled'), st

# 'invoiced' quick button se kabhi nahi
for st in r.ALLOWED_QUICK:
    assert not r.can_quick_change(st, 'invoiced'), st
assert 'Convert to Invoice' in r.quick_change_error('pending', 'invoiced')

# invoiced / cancelled se wapas nahi
for new in ('pending', 'confirmed', 'processing', 'ready', 'delivered', 'cancelled'):
    assert not r.can_quick_change('invoiced', new)
    assert not r.can_quick_change('cancelled', new)
assert 'nahi badal sakta' in r.quick_change_error('cancelled', 'pending')

# peeche ya chhalang nahi
assert not r.can_quick_change('ready', 'pending')
assert not r.can_quick_change('pending', 'ready')
assert not r.can_quick_change('pending', 'delivered')
assert not r.can_quick_change('delivered', 'processing')

# theek badlav par error None
assert r.quick_change_error('pending', 'confirmed') is None
# unknown status se kuch nahi
assert not r.can_quick_change('weird', 'cancelled')
print('order_status_rules: all ok')
