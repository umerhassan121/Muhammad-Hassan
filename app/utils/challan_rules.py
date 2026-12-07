"""Wholesale Step 6: challan (apni gari se delivery) ke pure qaide. Django ki zaroorat nahi.

  pending_by_product(ordered, delivered)         {pid: baqi qty} (sirf jo > 0 hon)
  parse_requested(raw, pending, names)           (qtys, errors)  form ki qty check
  allocate_lines(lines, delivered, requested)    order ki lines par qty banto (price ke saath)
  pending_after_each(total_ordered, challan_qtys) har challan ke baad kitna baqi
  summary_text(rows)                             notification ke liye "Urea x 60, DAP x 5"
"""
import math

EPS = 1e-6


def _num(v):
    return round(float(v or 0), 3)


def fmt_qty(q):
    return f'{_num(q):g}'


def pending_by_product(ordered, delivered):
    """ordered / delivered: {product_id: qty}. Return {product_id: baqi qty} (sirf jahan baqi > 0)."""
    out = {}
    for pid, qty in ordered.items():
        left = _num(qty) - _num(delivered.get(pid, 0))
        if left > EPS:
            out[pid] = round(left, 3)
    return out


def parse_requested(raw, pending, names=None):
    """Form se aayi qty ko check karo.

    raw: {product_id: text ya None}. Khali / missing = 0 (is item ko is challan mein nahi bhejna).
    Return (qtys, errors): qtys sirf wo {product_id: qty} jin ki qty > 0 hai.
    Errors: galat number, manfi, pending se zyada, ya kuch bhi na bheja ho.
    """
    names = names or {}
    qtys, errors = {}, []
    for pid in sorted(pending):
        text = raw.get(pid)
        if text is None or str(text).strip() == '':
            continue
        label = names.get(pid, f'#{pid}')
        try:
            qty = float(str(text).strip())
        except ValueError:
            errors.append(f'{label}: qty sahi number nahi hai.')
            continue
        if math.isnan(qty) or math.isinf(qty):
            errors.append(f'{label}: qty sahi number nahi hai.')
            continue
        qty = round(qty, 3)
        if qty < 0:
            errors.append(f'{label}: qty manfi nahi ho sakti.')
        elif qty > pending[pid] + EPS:
            errors.append(f'{label}: baqi sirf {fmt_qty(pending[pid])} hai, {fmt_qty(qty)} nahi bhej sakte.')
        elif qty > EPS:
            qtys[pid] = qty
    if not errors and not qtys:
        errors.append('Kam az kam ek item ki qty likhein.')
    return qtys, errors


def allocate_lines(lines, delivered, requested):
    """Product ki bheji jane wali qty ko order ki lines par banto.

    lines: [(line_id, product_id, qty, price)] order ki lines (isi tarteeb se).
    delivered: {product_id: ab tak bheji hui qty} (pehle ke challans).
    requested: {product_id: is challan ki qty}.
    Pehle ki delivered qty sab se purani lines se ghatti hai, phir nayi qty baqi lines mein jati hai.
    Return [(line_id, product_id, qty, price, line_order_qty, line_pending_after)].
    """
    left_delivered = {pid: _num(q) for pid, q in delivered.items()}
    to_ship = {pid: _num(q) for pid, q in requested.items()}
    out = []
    for line_id, pid, qty, price in lines:
        qty = _num(qty)
        used = min(qty, left_delivered.get(pid, 0))
        left_delivered[pid] = left_delivered.get(pid, 0) - used
        room = qty - used
        take = min(room, to_ship.get(pid, 0))
        if take > EPS:
            to_ship[pid] -= take
            out.append((line_id, pid, round(take, 3), price, qty, round(max(room - take, 0), 3)))
    return out


def pending_after_each(total_ordered, challan_qtys):
    """Challans ki qty (tarteeb se) -> har challan ke baad order ka kitna maal baqi hai."""
    left, out = _num(total_ordered), []
    for q in challan_qtys:
        left = max(left - _num(q), 0)
        out.append(round(left, 3))
    return out


def summary_text(rows):
    """rows: [(naam, qty)] -> 'Urea x 60, DAP x 5'."""
    return ', '.join(f'{name} x {fmt_qty(qty)}' for name, qty in rows)
