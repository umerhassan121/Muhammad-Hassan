import importlib.util
from decimal import Decimal as D

spec = importlib.util.spec_from_file_location(
    'pcc', __file__.replace('tests/test_purchase_cash_check_pure.py', 'app/utils/purchase_cash_check.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

lines = [('2', '100'), ('3', '50.50')]               # 200 + 151.50 = 351.50
assert m.bill_total(lines) == D('351.50')
assert m.cash_used_error(D('0'), D('0'), lines) is None                    # credit purchase
assert m.cash_used_error(D('351.50'), D('351.50'), lines) is None          # exactly the bill
assert m.cash_used_error(D('100'), D('351.50'), lines) is None             # mixed
assert 'bill total' in m.cash_used_error(D('400'), D('500'), lines)         # paid is big, bill is not
assert 'paid' in m.cash_used_error(D('200'), D('100'), lines)               # more than paid
assert m.cash_used_error(D('-1'), D('0'), lines)                            # negative
assert m.cash_used_error(D('5'), D('5'), [('x', '1')])                      # bad number -> message, no crash
assert m.cash_used_error(D('5'), D('5'), [])                                # no lines -> bill is 0
print('OK')
