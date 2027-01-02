"""Frontend views: finance/income_sources

Parent -> child income sources with a daily income / expense entry.
  /income-sources/                  dashboard: every source with its rollup for a date range
  /income-sources/daily/            enter one day's income / expense for all sources at once
  /income-sources/add/ , edit/ ...  manage sources
  /income-sources/<id>/             one source: own + children totals, day by day
"""
from calendar import month_abbr
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.contrib.auth.decorators import login_required
from django.utils.http import url_has_allowed_host_and_scheme
from django.db import transaction
from django.http import HttpResponse
from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from django.db.models import Sum

from ...models import (CashBalance, Category, CompanyInfo, Customer, IncomeEntry, IncomeSource, ServiceIncome,
                       ServicePayment,
                       IncomeSourceCategory, ParentDue, ProfitTarget, SavingEntry, SourceDue, Warehouse)
from ...security.permissions import perm_required
from ...utils import income_report_export, income_sales_link, income_tree as tree
from ...utils import source_cash, source_due
from ...utils.parent_due_recovery import recovery_for_source
from ...utils.income_cash_split import cash_split, common_breakdown
from ...utils import income_forecast as fc
from ...utils import income_worth

ZERO = Decimal('0')
MAX_AMOUNT = Decimal('9999999999999.99')      # fits max_digits=15, decimal_places=2


# ----------------------------------------------------------------------------- helpers
def _company(request=None):
    ci = CompanyInfo.objects.first()
    return ci.name if ci else 'ERP System'


def _parse_date(value, default):
    try:
        return datetime.strptime((value or '').strip(), '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return default


def _parse_amount(value):
    """'' -> None (left empty), '1,250.5' -> Decimal. Raises ValueError for junk / negative / too big."""
    raw = (value or '').strip().replace(',', '')
    if raw == '':
        return None
    try:
        d = Decimal(raw)
    except InvalidOperation:
        raise ValueError('Invalid amount: %s' % value)
    if not d.is_finite() or d < 0 or d > MAX_AMOUNT:
        raise ValueError('Amount must be between 0 and %s: %s' % (MAX_AMOUNT, value))
    return d.quantize(Decimal('0.01'))


def _date_range(request):
    """(start, end, label) from ?from=&to=&range=today|month|30d|year. Default: this month."""
    today = date.today()
    rng = request.GET.get('range', '')
    if rng == 'today':
        return today, today, 'today'
    if rng == '30d':
        return today - timedelta(days=29), today, '30d'
    if rng == 'year':
        return date(today.year, 1, 1), today, 'year'
    if request.GET.get('from') or request.GET.get('to'):
        start = _parse_date(request.GET.get('from'), today.replace(day=1))
        end = _parse_date(request.GET.get('to'), today)
        if start > end:
            start, end = end, start
        return start, end, 'custom'
    return today.replace(day=1), today, 'month'


def _load_tree():
    """All sources in one query -> (rows by id, children_map, parent_of)."""
    rows = {s.id: s for s in IncomeSource.objects.all()}
    children_map = tree.build_children_map((s.id, s.parent_id) for s in rows.values())
    parent_of = {s.id: s.parent_id for s in rows.values()}
    return rows, children_map, parent_of


def _category_map():
    """{source_id: [category ids]} of the category-linked sources."""
    out = {}
    for sid, cid in IncomeSourceCategory.objects.values_list('source_id', 'category_id'):
        out.setdefault(sid, []).append(cid)
    return out


def _category_names():
    """{source_id: [category names]} of the category-linked sources (for the badges)."""
    out = {}
    for sid, name in (IncomeSourceCategory.objects.select_related('category')
                      .order_by('category__name').values_list('source_id', 'category__name')):
        out.setdefault(sid, []).append(name)
    return out


def _own_by_day(start, end):
    """{(source_id, date): (income, expense)} of what is booked directly on each source.
    Manual sources: their saved entries. Sales-linked sources: computed live from Sales / POS
    (any manual entries a source may still have from before it was linked are ignored)."""
    linked = {s.id: s for s in IncomeSource.objects.filter(link_type__in=('sales', 'category'))}
    cats = _category_map()
    out = {}
    qs = (IncomeEntry.objects.filter(entry_date__gte=start, entry_date__lte=end)
          .values_list('source_id', 'entry_date', 'income', 'expense'))
    for sid, d, inc, exp in qs:
        if sid not in linked:
            i, e = out.get((sid, d), (ZERO, ZERO))          # several entries on one day add up
            out[(sid, d)] = (i + (inc or ZERO), e + (exp or ZERO))
    for sid, d, amt, cost in (ServiceIncome.objects.filter(entry_date__gte=start, entry_date__lte=end)
                              .exclude(source_id__in=list(linked)).values_list('source_id', 'entry_date', 'amount', 'cost')):
        i, e = out.get((sid, d), (ZERO, ZERO))
        out[(sid, d)] = (i + amt, e + cost)
    for sid, src in linked.items():
        if src.is_category_linked:
            figures = income_sales_link.sales_daily(start, end, None, src.expense_basis, cats.get(sid, []))
        else:
            figures = income_sales_link.sales_daily(start, end, src.link_warehouse_id, src.expense_basis)
        for d, (inc, exp) in figures.items():
            out[(sid, d)] = (inc, exp)
    return out


def _stock_info(sources, sale=False):
    """Unsold stock value (information only) for the given sources that use Purchases as expense.
    Returns None when none of them does. Each warehouse / category is counted once (the link rules forbid
    overlaps)."""
    return _stock_sum(sources, income_sales_link.unsold_stock_sale_value if sale
                      else income_sales_link.unsold_stock_value)


def _stock_unpriced(sources):
    """Number of batches on the shelf without a selling price, for the same sources / filters as
    _stock_info. Returns None when none of the sources uses Purchases as expense."""
    return _stock_sum(sources, income_sales_link.no_selling_price_batches)


def _stock_sum(sources, value_of):
    used = [s for s in sources if s.uses_purchases]
    if not used:
        return None
    cats = _category_map()
    seen, total = set(), ZERO
    for s in used:
        if s.is_category_linked:
            total += value_of(None, cats.get(s.id, []))
            continue
        key = s.link_warehouse_id
        if key in seen:
            continue
        seen.add(key)
        total += value_of(key)
    return total


def _saving_own():
    """{source_id: balance} of the saving entered directly on each source (in - out)."""
    own = {}
    for sid, kind, tot in (SavingEntry.objects.values_list('source_id', 'kind').annotate(t=Sum('amount'))):
        own[sid] = own.get(sid, ZERO) + (tot if kind == 'in' else -tot)
    return own


def _saving_rollup(children_map, own):
    """{source_id: balance incl. every child} - each entry counted once."""
    pairs = {sid: (bal, ZERO) for sid, bal in own.items()}
    return {sid: i for sid, (i, _e) in tree.rollup(children_map, pairs).items()}


def _sales_keys(sources):
    """Distinct warehouse keys (None = all sales) of the Sales-linked sources, so each sale is counted once."""
    keys = []
    for s in sources:
        if s.link_type == 'sales' and s.link_warehouse_id not in keys:
            keys.append(s.link_warehouse_id)
    if None in keys:
        return [None]
    return keys


def _service_baqi_map(source_ids):
    """{customer_id: baqi} of the services given by the (manual) sources: amount - everything received so far."""
    if not source_ids:
        return {}
    paid = dict(ServicePayment.objects.filter(service__source_id__in=source_ids).order_by()
                .values_list('service_id').annotate(t=Sum('amount')))
    out = {}
    for sid, cid, amt in ServiceIncome.objects.filter(source_id__in=source_ids, customer__isnull=False) \
            .values_list('id', 'customer_id', 'amount'):
        out[cid] = out.get(cid, ZERO) + amt - paid.get(sid, ZERO)
    return out


def _baqi_info(sources, top=5):
    """{'total', 'count', 'top'} of the customers' baqi (udhaar) over the automatic sources, or None when
    there are none. Only customers who still owe money are counted."""
    keys = _sales_keys(sources)
    cats = _category_map()
    cat_sources = [s for s in sources if s.is_category_linked]
    service_baqi = _service_baqi_map([s.id for s in sources if not s.is_sales_linked])
    if not keys and not cat_sources and not service_baqi:
        return None
    merged = dict(service_baqi)
    for key in keys:
        for cid, amt in income_sales_link.customer_baqi_map(key).items():
            merged[cid] = merged.get(cid, ZERO) + amt
    for src in cat_sources:
        for cid, amt in income_sales_link.customer_baqi_map(None, cats.get(src.id, [])).items():
            merged[cid] = merged.get(cid, ZERO) + amt
    owing = {cid: a for cid, a in merged.items() if a > 0}
    best = sorted(owing.items(), key=lambda kv: kv[1], reverse=True)[:top]
    names = dict(Customer.objects.filter(id__in=[c for c, _a in best]).values_list('id', 'name'))
    return {'total': sum(owing.values(), ZERO), 'count': len(owing),
            'top': [(names.get(c, '#%s' % c), a) for c, a in best]}


def _dena_info(sources, top=5):
    """{'total', 'count', 'top'} of what is still owed to the vendors (supplier udhaar) over the automatic sources,
    or None when there are none. Only vendors we still owe money are counted."""
    from ...models import Vendor
    keys = _sales_keys(sources)
    cats = _category_map()
    cat_sources = [s for s in sources if s.is_category_linked]
    if not keys and not cat_sources:
        return None
    merged = {}
    for key in keys:
        for vid, amt in income_sales_link.vendor_dena_map(key).items():
            merged[vid] = merged.get(vid, ZERO) + amt
    for src in cat_sources:
        for vid, amt in income_sales_link.vendor_dena_map(None, cats.get(src.id, [])).items():
            merged[vid] = merged.get(vid, ZERO) + amt
    owing = {vid: a for vid, a in merged.items() if a > 0}
    best = sorted(owing.items(), key=lambda kv: kv[1], reverse=True)[:top]
    names = dict(Vendor.objects.filter(id__in=[v for v, _a in best]).values_list('id', 'name'))
    return {'total': sum(owing.values(), ZERO), 'count': len(owing),
            'top': [(names.get(v, '#%s' % v), a) for v, a in best]}


def _service_rows(source):
    """The services given by one source (newest first) with what was received and what is still baqi."""
    out = []
    for svc in ServiceIncome.objects.filter(source=source).select_related('customer').prefetch_related('payments')[:100]:
        paid = sum((p.amount for p in svc.payments.all()), ZERO)
        out.append({'svc': svc, 'paid': paid, 'balance': svc.amount - paid, 'payments': list(svc.payments.all())})
    return out


def _target_info(source, balance):
    """Progress of the saving goal of one source (None when no target is set)."""
    target = source.saving_target
    if not target or target <= 0:
        return None
    remaining = max(target - balance, ZERO)
    pct = min(int((balance / target) * 100), 100) if balance > 0 else 0
    info = {'target': target, 'balance': balance, 'remaining': remaining, 'pct': pct,
            'date': source.saving_target_date, 'done': balance >= target, 'days_left': None, 'per_day': None}
    if source.saving_target_date and not info['done']:
        days = (source.saving_target_date - date.today()).days
        info['days_left'] = days
        if days > 0:
            info['per_day'] = (remaining / days).quantize(Decimal('0.01'))
    return info


def _cash_move(amount, to_cash, user, text, source_id=None, origin=''):
    """Move money in (to_cash True) or out of the main Cash Balance. A cash-out that is bigger than the
    balance raises ValidationError, which the callers turn into an error message (and a rollback).
    source_id + origin: the move is saved with its source (CashSourceShare), so the Cash split is a real
    record and not a recalculation."""
    if not amount:
        return
    CashBalance.update_balance(amount=amount, transaction_type='deposit' if to_cash else 'withdraw',
                               user=user, description=text,
                               shares={source_id: amount} if source_id else None, origin=origin)


def _cash_name(source):
    """Message ke liye: kis cash par asar pada - child ka apna cash ya main cash."""
    return 'child ka cash' if getattr(source, 'parent_id', None) else 'main cash'


def _entry_cash(moves, source_id, user, text):
    """source_cash.entry_moves() ke harkat post karo: uses_source -> source ka cash (child ka pocket / root ka
    main cash), warna seedha main cash (bina source)."""
    for amount, to_cash, uses_source in moves:
        _cash_move(amount, to_cash, user, text, source_id=source_id if uses_source else None, origin='entries')


def _main_cash():
    cb = CashBalance.objects.first()
    return cb.balance if cb else ZERO


def _sum_by_source(by_day):
    own = {}
    for (sid, _d), (inc, exp) in by_day.items():
        i, e = own.get(sid, (ZERO, ZERO))
        own[sid] = (i + inc, e + exp)
    return own


def _own_totals(start, end):
    return _sum_by_source(_own_by_day(start, end))


def _money_row(inc, exp):
    return {'income': inc, 'expense': exp, 'profit': tree.profit(inc, exp)}


def _growth(cur_inc, cur_exp, prev_inc, prev_exp):
    """Profit growth against an earlier period: change (Rs), pct and a direction
    ('up' / 'down' / 'flat' / 'new' = nothing before / 'none' = nothing at all).
    Also 'prev' / 'cur' profit and 'prev_w' / 'cur_w' (0-100) so a template can draw a before / after bar."""
    cur, prev = tree.profit(cur_inc, cur_exp), tree.profit(prev_inc, prev_exp)
    change = cur - prev
    scale = max(abs(cur), abs(prev))
    widths = {'prev_w': int(abs(prev) * 100 / scale) if scale else 0,
              'cur_w': int(abs(cur) * 100 / scale) if scale else 0}
    base = {'change': change, 'prev': prev, 'cur': cur, **widths}
    if not (prev_inc or prev_exp):
        return {**base, 'dir': 'new' if (cur_inc or cur_exp) else 'none', 'pct': None}
    direction = 'up' if change > 0 else 'down' if change < 0 else 'flat'
    return {**base, 'dir': direction, 'pct': _pct(change, prev)}


# ----------------------------------------------------------------------------- dashboard
@login_required
@perm_required('view_income_sources')
def income_dashboard(request):
    start, end, range_key = _date_range(request)
    show_inactive = request.GET.get('inactive') == '1'
    rows, children_map, _ = _load_tree()
    by_day = _own_by_day(start, end)
    own = _sum_by_source(by_day)
    totals = tree.rollup(children_map, own)

    # Previous period of the same length, straight before `start` (for the growth column)
    span = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span - 1)
    prev_own = _sum_by_source(_own_by_day(prev_start, prev_end))
    prev_totals = tree.rollup(children_map, prev_own)

    sav_own = _saving_own()
    sav_total = _saving_rollup(children_map, sav_own)
    split = cash_split()
    pockets = source_cash.pockets_overview()
    pockets_by_id = {p['source'].id: p['balance'] for p in pockets}
    pockets_total = sum((p['balance'] for p in pockets), ZERO)
    names = {i: s.name for i, s in rows.items()}
    table = []
    for sid, depth in tree.flatten_tree(children_map, names):
        s = rows[sid]
        if not s.is_active and not show_inactive:
            continue
        inc, exp = totals.get(sid, (ZERO, ZERO))
        own_inc, own_exp = own.get(sid, (ZERO, ZERO))
        table.append({
            'source': s, 'depth': depth, 'indent': depth * 22,
            'has_children': bool(children_map.get(sid)),
            **_money_row(inc, exp),
            'own_income': own_inc, 'own_expense': own_exp, 'own_profit': tree.profit(own_inc, own_exp),
            'saving': sav_total.get(sid, ZERO),
            'cash_own': split['own'].get(sid, ZERO), 'cash_total': split['total'].get(sid, ZERO),
            'is_child': s.parent_id is not None, 'pocket': pockets_by_id.get(sid, ZERO),
            'target_info': _target_info(rows[sid], sav_own.get(sid, ZERO)),
            # parent = its own entries + every child; child = its own (and its children's) figures
            'growth': _growth(inc, exp, *prev_totals.get(sid, (ZERO, ZERO))),
        })

    # Growth driver of every parent: which direct child (or its own entries) moved its profit most
    for row in table:
        sid = row['source'].id
        if not row['has_children']:
            row['driver'] = None
            continue
        cands = []
        o_i, o_e = own.get(sid, (ZERO, ZERO))
        po_i, po_e = prev_own.get(sid, (ZERO, ZERO))
        cands.append(('Own entries', tree.profit(o_i, o_e) - tree.profit(po_i, po_e)))
        for c in children_map.get(sid, []):
            if c in rows and (rows[c].is_active or show_inactive):
                c_i, c_e = totals.get(c, (ZERO, ZERO))
                pc_i, pc_e = prev_totals.get(c, (ZERO, ZERO))
                cands.append((rows[c].name, tree.profit(c_i, c_e) - tree.profit(pc_i, pc_e)))
        cands = [c for c in cands if c[1]]
        best = max(cands, key=lambda c: abs(c[1])) if cands else None
        row['driver'] = {'name': best[0], 'change': best[1]} if best else None

    # Grand total = every entry once (= sum of all top-level parents).
    g_inc = sum((i for i, _e in own.values()), ZERO)
    g_exp = sum((e for _i, e in own.values()), ZERO)

    # Today (always shown, whatever range is chosen)
    today_all = _own_totals(date.today(), date.today())
    t_inc = sum((i for i, _e in today_all.values()), ZERO)
    t_exp = sum((e for _i, e in today_all.values()), ZERO)

    # Day-by-day totals of the range (all sources)
    per_date = {}
    for (_sid, d), (inc, exp) in by_day.items():
        i, e = per_date.get(d, (ZERO, ZERO))
        per_date[d] = (i + inc, e + exp)
    # The day before the range is needed for the growth of its first day
    for (_sid, d), (inc, exp) in _own_by_day(start - timedelta(days=1), start - timedelta(days=1)).items():
        i, e = per_date.get(d, (ZERO, ZERO))
        per_date[d] = (i + inc, e + exp)
    daily = [{'date': d, **_money_row(i, e), 'growth': _growth(i, e, *per_date.get(d - timedelta(days=1), (ZERO, ZERO)))}
             for d, (i, e) in sorted(per_date.items(), reverse=True) if start <= d <= end]
    peak = max([abs(d['profit']) for d in daily] or [ZERO])
    for d in daily:
        d['bar'] = int(abs(d['profit']) * 100 / peak) if peak else 0

    context = {
        'company_name': _company(),
        'table': table,
        'start': start, 'end': end, 'range_key': range_key,
        'show_inactive': show_inactive,
        'grand': _money_row(g_inc, g_exp),
        'grand_growth': _growth(g_inc, g_exp,
                                sum((i for i, _e in prev_own.values()), ZERO),
                                sum((e for _i, e in prev_own.values()), ZERO)),
        'prev_start': prev_start, 'prev_end': prev_end,
        'today': _money_row(t_inc, t_exp),
        'daily': daily,
        'parent_count': sum(1 for s in rows.values() if s.parent_id is None and s.is_active),
        'child_count': sum(1 for s in rows.values() if s.parent_id is not None and s.is_active),
        'today_date': date.today(),
        'stock_value': _stock_info([x for x in rows.values() if x.is_active]),
        'pending_today': _pending_today(rows),
        'saving_all': sum((b for b in sav_own.values()), ZERO),
        'baqi': _baqi_info([x for x in rows.values() if x.is_active], top=0),
        'dena': _dena_info([x for x in rows.values() if x.is_active], top=0),
        'main_cash': _main_cash(),
        **_loan_dashboard(rows),
        'pockets': pockets, 'pockets_total': pockets_total, 'shop_cash': _main_cash() + pockets_total,
        'cash_split': split,
        'unassigned': _unassigned(start, end),
        'category_names': {sid: names for sid, names in _category_names().items()},
    }
    return render(request, 'income_sources/dashboard.html', context)


# ----------------------------------------------------------------------------- source CRUD
def _unassigned(start, end):
    """Net sales of the range that no category-linked source picks up (None when there is no such source)."""
    if not IncomeSource.objects.filter(link_type='category').exists():
        return None
    mapped = list(IncomeSourceCategory.objects.values_list('category_id', flat=True))
    amt = income_sales_link.unassigned_income(start, end, mapped)
    return amt if amt else None


def _category_choices(source=None):
    """All product categories with the source that already owns them (so the form can disable those)."""
    owner = {cid: (sid, name) for cid, sid, name in
             IncomeSourceCategory.objects.values_list('category_id', 'source_id', 'source__name')}
    out = []
    for c in Category.objects.all().order_by('name'):
        sid, sname = owner.get(c.id, (None, ''))
        mine = source is not None and sid == source.id
        out.append({'id': c.id, 'name': c.name, 'taken_by': '' if (sid is None or mine) else sname})
    return out


def _source_form_context(source=None, form=None):
    rows, children_map, parent_of = _load_tree()
    blocked = set(tree.descendant_ids(children_map, source.id)) if source else set()
    names = {i: s.name for i, s in rows.items()}
    choices = []
    for sid, depth in tree.flatten_tree(children_map, names):
        if sid in blocked or not rows[sid].is_active:
            continue
        choices.append({'id': sid, 'label': ('— ' * depth) + rows[sid].name})
    return {
        'company_name': _company(),
        'source': source,
        'parent_choices': choices,
        'warehouses': Warehouse.objects.all().order_by('name'),
        'form': form or {},
        'category_choices': _category_choices(source),
    }


def _read_link(post):
    """-> (link_type, warehouse_or_None, error). Warehouse only matters for the Sales link."""
    link_type = post.get('link_type', 'manual')
    if link_type not in ('manual', 'sales', 'category'):
        return 'manual', None, 'Invalid link type.'
    if link_type == 'manual':
        return 'manual', None, None
    if link_type == 'category':
        return 'category', None, None
    wh_id = post.get('link_warehouse') or ''
    if not wh_id:
        return 'sales', None, None
    try:
        wh = Warehouse.objects.filter(pk=int(wh_id)).first()
    except ValueError:
        wh = None
    if not wh:
        return 'sales', None, 'Selected warehouse was not found.'
    return 'sales', wh, None


def _read_basis(post, link_type):
    """Expense basis of a Sales-linked source: 'cogs' (default) or 'purchase'."""
    if link_type == 'manual':
        return 'cogs'
    return 'purchase' if post.get('expense_basis') == 'purchase' else 'cogs'


def _read_categories(post, link_type):
    """-> (category ids, error) for a category-linked source."""
    if link_type != 'category':
        return [], None
    ids = []
    for raw in post.getlist('categories'):
        try:
            ids.append(int(raw))
        except ValueError:
            continue
    ids = list(dict.fromkeys(ids))
    if not ids:
        return [], 'Choose at least one product category for this source.'
    if Category.objects.filter(pk__in=ids).count() != len(ids):
        return [], 'A selected category was not found.'
    return ids, None


def _link_error(link_type, warehouse, source_id, category_ids=()):
    """Stop the same sale / purchase line being counted in two sources."""
    others = IncomeSource.objects.exclude(pk=source_id) if source_id else IncomeSource.objects.all()
    if link_type == 'sales':
        if others.filter(link_type='category').exists():
            return ('A source linked by Product Category already exists. Warehouse-linked and category-linked '
                    'sources cannot be used together (the same sale would be counted twice).')
        linked = [(s.id, s.link_warehouse_id) for s in IncomeSource.objects.filter(link_type='sales')]
        return tree.sales_link_conflict(linked, (source_id, warehouse.id if warehouse else None))
    if link_type == 'category':
        if others.filter(link_type='sales').exists():
            return ('A warehouse-linked (Sales / POS) source already exists. Warehouse-linked and category-linked '
                    'sources cannot be used together (the same sale would be counted twice).')
        taken = (IncomeSourceCategory.objects.filter(category_id__in=category_ids)
                 .exclude(source_id=source_id or 0).select_related('source', 'category').first())
        if taken:
            return 'Category "%s" already belongs to source "%s".' % (taken.category.name, taken.source.name)
    return None


def _save_categories(source, category_ids):
    """Replace the category links of a source (none unless it is category-linked)."""
    IncomeSourceCategory.objects.filter(source=source).exclude(category_id__in=category_ids).delete()
    have = set(IncomeSourceCategory.objects.filter(source=source).values_list('category_id', flat=True))
    for cid in category_ids:
        if cid not in have:
            IncomeSourceCategory.objects.create(source=source, category_id=cid)


@login_required
@perm_required('view_income_sources', post='manage_income_sources')
def income_source_create(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        parent_id = request.POST.get('parent') or None
        link_type, link_wh, link_err = _read_link(request.POST)
        cat_ids, cat_err = _read_categories(request.POST, link_type)
        form = {'name': name, 'parent': parent_id or '', 'description': request.POST.get('description', '').strip(),
                'is_active': request.POST.get('is_active') == 'on',
                'link_type': link_type, 'link_warehouse': link_wh.id if link_wh else '',
                'expense_basis': _read_basis(request.POST, link_type), 'categories': cat_ids}
        parent = None
        error = link_err or cat_err
        if not name:
            error = 'Source name is required.'
        elif parent_id and not error:
            parent = IncomeSource.objects.filter(pk=parent_id, is_active=True).first()
            if not parent:
                error = 'Selected parent source was not found or is inactive.'
        if not error and IncomeSource.objects.filter(name__iexact=name, parent=parent).exists():
            error = 'A source named "%s" already exists under this parent.' % name
        if not error:
            error = _link_error(link_type, link_wh, None, cat_ids)
        if error:
            messages.error(request, error)
            return render(request, 'income_sources/source_form.html', _source_form_context(form=form))
        src = IncomeSource.objects.create(name=name, parent=parent, description=form['description'],
                                          is_active=form['is_active'], link_type=link_type,
                                          link_warehouse=link_wh, expense_basis=form['expense_basis'],
                                          created_by=request.user)
        _save_categories(src, cat_ids)
        messages.success(request, 'Source "%s" created.' % src.name)
        if request.POST.get('save_and_child'):
            return redirect('%s?parent=%s' % (request.path, src.id))
        return redirect('income_source_detail', pk=src.pk)

    form = {'parent': request.GET.get('parent', ''), 'is_active': True, 'link_type': 'manual', 'categories': []}
    return render(request, 'income_sources/source_form.html', _source_form_context(form=form))


@login_required
@perm_required('view_income_sources', post='manage_income_sources')
def income_source_edit(request, pk):
    source = get_object_or_404(IncomeSource, pk=pk)
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        parent_id = request.POST.get('parent') or None
        link_type, link_wh, link_err = _read_link(request.POST)
        cat_ids, cat_err = _read_categories(request.POST, link_type)
        form = {'name': name, 'parent': parent_id or '', 'description': request.POST.get('description', '').strip(),
                'is_active': request.POST.get('is_active') == 'on',
                'link_type': link_type, 'link_warehouse': link_wh.id if link_wh else '',
                'expense_basis': _read_basis(request.POST, link_type), 'categories': cat_ids}
        rows, _children_map, parent_of = _load_tree()
        parent = None
        error = link_err or cat_err
        if not name:
            error = 'Source name is required.'
        elif parent_id and not error:
            try:
                parent = rows.get(int(parent_id))
            except ValueError:
                parent = None
            if not parent:
                error = 'Selected parent source was not found.'
            elif tree.would_create_cycle(parent_of, source.id, parent.id):
                error = 'A source cannot be placed under itself or under one of its own children.'
        if not error and IncomeSource.objects.filter(name__iexact=name, parent=parent).exclude(pk=source.pk).exists():
            error = 'A source named "%s" already exists under this parent.' % name
        if not error:
            error = _link_error(link_type, link_wh, source.id, cat_ids)
        if error:
            messages.error(request, error)
            return render(request, 'income_sources/source_form.html', _source_form_context(source, form))
        source.name = name
        source.parent = parent
        source.description = form['description']
        source.is_active = form['is_active']
        source.link_type = link_type
        source.link_warehouse = link_wh
        source.expense_basis = form['expense_basis']
        source.save()
        _save_categories(source, cat_ids)
        messages.success(request, 'Source "%s" updated.' % source.name)
        return redirect('income_source_detail', pk=source.pk)

    form = {'name': source.name, 'parent': source.parent_id or '', 'description': source.description,
            'is_active': source.is_active, 'link_type': source.link_type,
            'link_warehouse': source.link_warehouse_id or '', 'expense_basis': source.expense_basis,
            'categories': list(source.category_links.values_list('category_id', flat=True))}
    return render(request, 'income_sources/source_form.html', _source_form_context(source, form))


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_source_toggle(request, pk):
    source = get_object_or_404(IncomeSource, pk=pk)
    source.is_active = not source.is_active
    source.save(update_fields=['is_active', 'updated_at'])
    messages.success(request, 'Source "%s" is now %s.' % (source.name, 'active' if source.is_active else 'inactive'))
    nxt = request.POST.get('next', '')
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect('income_dashboard')


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_source_delete(request, pk):
    """Delete only an empty source (no entries, no children). Otherwise: deactivate instead."""
    source = get_object_or_404(IncomeSource, pk=pk)
    if source.children.exists():
        messages.error(request, 'Cannot delete "%s": it has child sources. Delete or move them first.' % source.name)
    elif source.savings.exists():
        messages.error(request, 'Cannot delete "%s": it has saving entries. Make it inactive instead.' % source.name)
    elif source.entries.exists():
        messages.error(request, 'Cannot delete "%s": it has income entries. Make it inactive instead.' % source.name)
    else:
        name = source.name
        source.delete()
        messages.success(request, 'Source "%s" deleted.' % name)
        return redirect('income_dashboard')
    return redirect('income_source_detail', pk=source.pk)


# ----------------------------------------------------------------------------- source detail
def _detail_cash(source, children_map, rows):
    """Root source ka main cash mein hissa (children ka cash main cash mein nahi, unke apne pocket mein hai)."""
    split = cash_split()
    kids = [{'source': rows[c], 'own': split['own'].get(c, ZERO), 'total': split['total'].get(c, ZERO)}
            for c in sorted(children_map.get(source.id, []), key=lambda i: rows[i].name.lower())]
    return {'own': split['own'].get(source.id, ZERO), 'total': split['total'].get(source.id, ZERO),
            'kids': kids, 'main': split['main'], 'common': split['common'],
            'parts': split['parts'].get(source.id, [])}


def _pocket_context(source, children_map, rows):
    """Child: apna cash (pocket) + ledger. Parent: har direct child ka cash aur unka jor."""
    kids = [{'source': rows[c], 'balance': source_cash.pocket_balance(c)}
            for c in sorted(children_map.get(source.id, []), key=lambda i: rows[i].name.lower())]
    is_child = source.parent_id is not None
    return {'is_child': is_child,
            'balance': source_cash.pocket_balance(source.id) if is_child else ZERO,
            'ledger': source_cash.ledger_rows(source.id) if is_child else [],
            'kids': kids, 'kids_total': sum((k['balance'] for k in kids), ZERO)}


@login_required
@perm_required('view_income_sources')
def income_reconcile(request):
    """Milan: kya sources ke number bharose ke hain? (double counting, chhooti hui sale / entry)."""
    from django.db.models import Max
    from ...utils import income_reconcile as rc

    start, end, range_key = _date_range(request)
    rows, children_map, _parent_of = _load_tree()
    by_day = _own_by_day(start, end)
    own = _sum_by_source(by_day)
    totals = tree.rollup(children_map, own)
    cats = _category_map()
    today = date.today()
    active = [s for s in rows.values() if s.is_active]

    # A: sales jo kisi source mein nahi aayi
    linked = [s for s in active if s.is_sales_linked]
    check_a = {'title': 'A. Har sale kisi source mein aayi?', 'items': [], 'skipped': not linked}
    if linked:
        all_inc = sum((v[0] for v in income_sales_link.sales_daily(start, end, None, 'cogs').values()), ZERO)
        got_inc = sum((own.get(s.id, (ZERO, ZERO))[0] for s in linked), ZERO)
        diff, ok = rc.compare(all_inc, got_inc)
        check_a.update(ok=ok, all_income=all_inc, linked_income=got_inc, diff=diff)
        if not ok:
            check_a['items'].append('Kul sales Rs. %s, sources mein Rs. %s. Farq Rs. %s (jo sale kisi source ki warehouse / category '
                                    'mein nahi, ya double gin gayi).' % (all_inc, got_inc, diff))
    else:
        check_a['ok'] = True

    # B: parent = apna + bachon ka jor
    bad = rc.rollup_gaps(children_map, own, totals)
    check_b = {'title': 'B. Parent ka jor = apna + bachon ka jor?', 'ok': not bad,
               'items': ['%s: hona chahiye %s / %s, mila %s / %s' % (rows[b[0]].name if b[0] in rows else b[0], b[1], b[2], b[3], b[4])
                         for b in bad]}

    # C: overlap
    infos = [{'id': s.id, 'name': s.name, 'link_type': s.link_type, 'warehouse_id': s.link_warehouse_id,
              'cats': cats.get(s.id, [])} for s in active]
    overlaps = rc.find_overlaps(infos)
    check_c = {'title': 'C. Koi sale do sources mein double to nahi?', 'ok': not overlaps,
               'items': ['%s (%s)' % (t, ', '.join(n)) for t, n in overlaps]}

    # D: manual sources ki entry
    last = {}
    for sid, m in IncomeEntry.objects.order_by().values_list('source_id').annotate(m=Max('entry_date')):
        last[sid] = m
    for sid, m in ServiceIncome.objects.order_by().values_list('source_id').annotate(m=Max('entry_date')):
        if sid not in last or m > last[sid]:
            last[sid] = m
    manual = [(s.id, s.name) for s in active if not s.is_sales_linked]
    # Sirf folder wale manual source (bache hain, apni koi entry kabhi nahi) - un se entry nahi maangi jati
    folders = rc.folder_ids([m[0] for m in manual], children_map, last.keys(), [s.id for s in active])
    manual = [m for m in manual if m[0] not in folders]
    stale = rc.stale_manual(manual, last, today, 3)
    check_d = {'title': 'D. Manual sources ki entry (pichle 3 din)', 'ok': not stale,
               'items': [('%s: aakhri entry %s' % (n, d.strftime('%d %b %Y')) if d else '%s: abhi tak koi entry nahi' % n)
                         for _i, n, d, _x in stale]}
    stale_ids = {x[0] for x in stale}

    labels = {'manual': 'Manual', 'sales': 'Sales (warehouse)', 'category': 'Sales (category)'}
    table = []
    for sid, depth in tree.flatten_tree(children_map, {i: s.name for i, s in rows.items()}):
        s = rows[sid]
        if not s.is_active:
            continue
        inc, exp = own.get(sid, (ZERO, ZERO))
        table.append({'source': s, 'depth': depth, 'link': labels.get(s.link_type, s.link_type), 'income': inc, 'expense': exp,
                      'profit': tree.profit(inc, exp), 'check': sid in stale_ids,
                      'last': last.get(sid)})

    checks = [check_a, check_b, check_c, check_d]
    problems = sum(1 for c in checks if not c.get('ok'))
    return render(request, 'income_sources/reconcile.html', {
        'company_name': _company(), 'start': start, 'end': end, 'range_key': range_key,
        'checks': checks, 'problems': problems, 'table': table,
        'total_income': sum((r['income'] for r in table), ZERO), 'total_expense': sum((r['expense'] for r in table), ZERO)})


def _pending_today(rows):
    """Active manual sources that have no entry (or service) for today yet - one small query each."""
    from ...utils import income_reconcile as rc

    manual = sorted(((s.id, s.name) for s in rows.values() if s.is_active and not s.is_sales_linked),
                    key=lambda x: x[1].lower())
    if not manual:
        return []
    today = date.today()
    done = set(IncomeEntry.objects.filter(entry_date=today).values_list('source_id', flat=True))
    done |= set(ServiceIncome.objects.filter(entry_date=today).values_list('source_id', flat=True))
    return rc.pending_today(manual, done)


def _kpi_extras(source, ctx, children):
    """Extra header tiles: profit margin, children count + best child, stock cost vs sale, total worth."""
    out = {}
    total = ctx['total']
    out['margin_pct'] = (total['profit'] * 100 / total['income']).quantize(Decimal('0.1')) if total['income'] else None

    out['children_count'] = len(children)
    best = max(children, key=lambda c: c['profit'], default=None)
    out['best_child'] = best if best and (best['income'] or best['expense']) else None

    cost = ctx.get('stock_value')
    sale = ctx.get('stock_sale_value')
    if cost is not None and sale is not None:
        out['stock_gap'] = sale - cost
        out['stock_has_gap'] = True

    # Kul sampatti = cash + stock + lena (customers / loans / children) - dena (vendors / loans / parent)
    pocket = ctx['pocket']
    cash = pocket['balance'] if pocket['is_child'] else ctx['main_cash'] + pocket['kids_total']
    stock = cost or ZERO
    lena = ((ctx.get('baqi') or {}).get('total') or ZERO) + (ctx.get('loan_to_total') or ZERO) + (ctx.get('due_kids_total') or ZERO)
    dena = ((ctx.get('dena') or {}).get('total') or ZERO) + (ctx.get('loan_by_total') or ZERO) + (ctx.get('due_balance') or ZERO)
    out['worth'] = income_worth.worth(cash, stock, lena, dena)
    out['worth_formula'] = income_worth.FORMULA
    out['worth_parts'] = income_worth.PARTS

    # Tabs jin mein abhi koi data nahi, chhupe rehte hain ("Aur" button se shuru hote hain)
    out['tab_loans_used'] = bool(ctx.get('loan_ledger') or ctx.get('loan_by_total') or ctx.get('loan_to_total'))
    out['tab_saving_used'] = bool(ctx.get('saving_entries') or ctx.get('saving_total') or ctx.get('saving_own') or ctx.get('target'))
    return out


@login_required
@perm_required('view_income_sources')
def income_source_detail(request, pk):
    source = get_object_or_404(IncomeSource, pk=pk)
    start, end, range_key = _date_range(request)
    rows, children_map, _ = _load_tree()
    by_day = _own_by_day(start, end)
    own = _sum_by_source(by_day)
    totals = tree.rollup(children_map, own)
    ids = tree.descendant_ids(children_map, source.id)
    id_set = set(ids)

    inc, exp = totals.get(source.id, (ZERO, ZERO))
    own_inc, own_exp = own.get(source.id, (ZERO, ZERO))

    # Direct children with their own rollup (and share of this source's income)
    children = []
    for cid in sorted(children_map.get(source.id, []), key=lambda i: rows[i].name.lower()):
        c_inc, c_exp = totals.get(cid, (ZERO, ZERO))
        children.append({
            'source': rows[cid], 'has_children': bool(children_map.get(cid)),
            **_money_row(c_inc, c_exp),
            'share': int(c_inc * 100 / inc) if inc else 0,
        })

    # Day by day (whole subtree)
    sub_days = {}
    own_days = {}
    for (sid, d), (i, e) in by_day.items():
        if sid in id_set:
            si, se = sub_days.get(d, (ZERO, ZERO))
            sub_days[d] = (si + i, se + e)
        if sid == source.id:
            own_days[d] = (i, e)
    days = []
    prev_day = start - timedelta(days=1)             # needed for the growth of the first day
    for (sid, d), (i, e) in _own_by_day(prev_day, prev_day).items():
        if sid in id_set:
            si, se = sub_days.get(d, (ZERO, ZERO))
            sub_days[d] = (si + i, se + e)
    for d, (d_inc, d_exp) in sorted(sub_days.items(), reverse=True):
        if not (start <= d <= end):
            continue
        o_inc, o_exp = own_days.get(d, (ZERO, ZERO))
        days.append({'date': d, **_money_row(d_inc, d_exp),
                     'growth': _growth(d_inc, d_exp, *sub_days.get(d - timedelta(days=1), (ZERO, ZERO))),
                     'own_income': o_inc, 'own_expense': o_exp, 'own_profit': tree.profit(o_inc, o_exp),
                     'kids_income': d_inc - o_inc, 'kids_expense': d_exp - o_exp,
                     'kids_profit': tree.profit(d_inc - o_inc, d_exp - o_exp)})
    peak = max([abs(d['profit']) for d in days] or [ZERO])
    for d in days:
        d['bar'] = int(abs(d['profit']) * 100 / peak) if peak else 0

    # This source's own entries (editable / deletable)
    entries = [] if source.is_sales_linked else list(
        IncomeEntry.objects.filter(source=source, entry_date__gte=start, entry_date__lte=end)
        .order_by('-entry_date')[:366])

    # Breadcrumb: parents above
    crumbs, cur, hops = [], source.parent_id, 0
    while cur and hops < 50:
        p = rows.get(cur)
        if not p:
            break
        crumbs.append(p)
        cur = p.parent_id
        hops += 1
    crumbs.reverse()

    sav_own = _saving_own()
    sav_total = _saving_rollup(children_map, sav_own)
    saving_entries = list(SavingEntry.objects.filter(source=source).select_related('created_by')[:100])
    n_days = len(days)
    context = {
        'company_name': _company(),
        'source': source, 'crumbs': crumbs,
        'start': start, 'end': end, 'range_key': range_key,
        'total': _money_row(inc, exp),
        'own': _money_row(own_inc, own_exp),
        'children': children,
        'days': days, 'entries': entries,
        'avg_profit': (tree.profit(inc, exp) / n_days).quantize(Decimal('0.01')) if n_days else ZERO,
        'n_days': n_days,
        'today_date': date.today(),
        'stock_value': _stock_info([rows[i] for i in tree.descendant_ids(children_map, source.id) if i in rows]),
        'stock_sale_value': _stock_info([rows[i] for i in tree.descendant_ids(children_map, source.id) if i in rows], sale=True),
        'stock_unpriced': _stock_unpriced([rows[i] for i in tree.descendant_ids(children_map, source.id) if i in rows]),
        'saving_own': sav_own.get(source.id, ZERO),
        'saving_total': sav_total.get(source.id, ZERO),
        'saving_entries': saving_entries,
        'baqi': _baqi_info([rows[i] for i in ids if i in rows]),
        'dena': _dena_info([rows[i] for i in ids if i in rows]),
        'services': _service_rows(source),
        'service_customers': list(Customer.objects.order_by('name').values_list('id', 'name')[:1500])
        if source.link_type == 'manual' else [],
        'target': _target_info(source, sav_own.get(source.id, ZERO)),
        'main_cash': _main_cash(),
        'pocket': _pocket_context(source, children_map, rows),
        'pending_today': _pending_today(rows),
        'cash_split': _detail_cash(source, children_map, rows),
        **_parent_due_context(source, children_map, rows),
        **_loan_context(source, rows),
        'source_categories': list(Category.objects.filter(income_source_link__source=source).order_by('name')
                                  .values_list('name', flat=True)) if source.is_category_linked else [],
    }
    context.update(_kpi_extras(source, context, children))
    return render(request, 'income_sources/source_detail.html', context)


# ----------------------------------------------------------------------------- daily entry (all sources)
@login_required
@perm_required('view_income_sources', post='manage_income_sources')
def income_daily_entry(request):
    entry_date = _parse_date(request.POST.get('entry_date') or request.GET.get('date'), date.today())
    rows, children_map, _ = _load_tree()
    names = {i: s.name for i, s in rows.items()}
    order = [(sid, depth) for sid, depth in tree.flatten_tree(children_map, names) if rows[sid].is_active]

    if request.method == 'POST':
        errors, saved, cleared, dues = [], 0, 0, 0
        to_save = []
        for sid, _depth in order:
            if rows[sid].is_sales_linked:
                continue                      # automatic from Sales, nothing to save
            raw_inc = request.POST.get('inc_%d' % sid, '')
            raw_exp = request.POST.get('exp_%d' % sid, '')
            note = request.POST.get('note_%d' % sid, '').strip()[:255]
            from_parent = bool(request.POST.get('par_%d' % sid)) and rows[sid].parent_id is not None
            try:
                inc, exp = _parse_amount(raw_inc), _parse_amount(raw_exp)
                rep = _parse_amount(request.POST.get('rep_%d' % sid, '')) if rows[sid].parent_id else None
            except ValueError as e:
                errors.append('%s: %s' % (rows[sid].name, e))
                continue
            to_save.append((sid, inc, exp, note, from_parent, rep))
        if errors:
            for e in errors[:5]:
                messages.error(request, e)
            return redirect('%s?date=%s' % (request.path, entry_date.isoformat()))

        try:
            with transaction.atomic():
                # Every save ADDS a new entry (a source can have many entries in one day).
                for sid, inc, exp, note, from_parent, rep in to_save:
                    label = '%s - %s' % (rows[sid].name, entry_date.strftime('%d %b %Y'))
                    entry = None
                    if not (inc is None and exp is None):      # something typed for this source
                        inc, exp = inc or ZERO, exp or ZERO
                        if not (inc == ZERO and exp == ZERO and not note):
                            entry = IncomeEntry.objects.create(source_id=sid, entry_date=entry_date, income=inc, expense=exp,
                                                               note=note, created_by=request.user,
                                                               cash_tracked=True, cash_net=inc - exp)
                            # Child + 'Parent ke paise se': income child ke cash mein, kharcha main (parent ke) cash se.
                            # Warna sirf (income - kharcha) ka farq source ke apne cash mein (child ka pocket).
                            from app.utils.source_cash import entry_moves
                            parent_paid = bool(from_parent and exp > ZERO)
                            _entry_cash(entry_moves(inc, exp, parent_paid), sid, request.user,
                                        'Income Source %s (daily entry)' % label)
                            saved += 1
                    # Child source: expense paid with the parent's money -> it owes that back (memo ledger only)
                    if from_parent and entry is not None and entry.expense > ZERO:
                        ParentDue.objects.create(source_id=sid, entry_date=entry_date, kind='use', amount=entry.expense,
                                                 note=(note or 'Purchase')[:255], entry=entry, created_by=request.user)
                        dues += 1
                    # Child source paid some back to the parent (never more than it owes)
                    if rep and rep > ZERO:
                        owed = _due_balances().get(sid, ZERO)
                        if rep > owed:
                            raise ValidationError('%s: parent ko sirf Rs. %s dena baqi hai, Rs. %s wapsi nahi ho sakti.'
                                                  % (rows[sid].name, owed, rep))
                        # Asli wapsi: child ke cash se parent ke cash mein (pocket mein kam ho to ValidationError)
                        source_cash.child_pays_parent(rows[sid], rep, request.user,
                                                      'Parent ko wapsi: %s (daily entry)' % rows[sid].name)
                        ParentDue.objects.create(source_id=sid, entry_date=entry_date, kind='repay', amount=rep,
                                                 note='Daily entry se wapsi', created_by=request.user, cash_moved=True)
                        dues += 1
        except ValidationError as exc:
            messages.error(request, 'Nothing was saved. ' + ' '.join(exc.messages))
            return redirect('%s?date=%s' % (request.path, entry_date.isoformat()))
        messages.success(request, '%d entr%s saved for %s.' % (saved, 'y' if saved == 1 else 'ies',
                                                             entry_date.strftime('%d %b %Y')))
        if dues:
            messages.info(request, 'Parent ke dena-wale hisaab mein %d entr%s darj hui.' % (dues, 'y' if dues == 1 else 'ies'))
        return redirect('%s?date=%s' % (request.path, entry_date.isoformat()))

    day_entries = list(IncomeEntry.objects.filter(entry_date=entry_date).select_related('source').order_by('-id'))
    booked = {}
    for e in day_entries:
        n, i, x = booked.get(e.source_id, (0, ZERO, ZERO))
        booked[e.source_id] = (n + 1, i + (e.income or ZERO), x + (e.expense or ZERO))
    auto = _own_by_day(entry_date, entry_date)
    form_rows = []
    for sid, depth in order:
        linked = rows[sid].is_sales_linked
        a_inc, a_exp = auto.get((sid, entry_date), (ZERO, ZERO))
        n, b_inc, b_exp = booked.get(sid, (0, ZERO, ZERO))
        form_rows.append({
            'source': rows[sid], 'depth': depth, 'indent': depth * 22,
            'has_children': bool(children_map.get(sid)),
            'linked': linked,
            'income': a_inc if linked else None,
            'expense': a_exp if linked else None,
            'booked_count': n, 'booked_income': b_inc, 'booked_expense': b_exp,
        })
    day_inc = sum((i for i, _e in auto.values()), ZERO)
    day_exp = sum((e for _i, e in auto.values()), ZERO)
    context = {
        'company_name': _company(),
        'entry_date': entry_date,
        'prev_date': entry_date - timedelta(days=1),
        'next_date': entry_date + timedelta(days=1),
        'rows': form_rows,
        'day_entries': day_entries,
        'day': _money_row(day_inc, day_exp),
        'today_date': date.today(),
    }
    return render(request, 'income_sources/daily_entry.html', context)


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_entry_delete(request, pk):
    entry = get_object_or_404(IncomeEntry, pk=pk)
    source_id, label = entry.source_id, entry.entry_date.strftime('%d %b %Y')
    try:
        with transaction.atomic():
            linked = list(entry.due_rows.filter(kind='use'))
            parent_paid = bool(linked)        # 'Parent ke paise se' wali entry: kharcha main cash se gaya tha
            if linked:
                owed = _due_balances().get(source_id, ZERO)
                if owed - sum((d.amount for d in linked), ZERO) < 0:
                    messages.error(request, 'Entry delete nahi ho sakti: is ka parent wala dena wapas ho chuka hai. Pehle parent ko wapsi wali entry delete karein.')
                    return _entry_back(request, source_id)
                entry.due_rows.filter(kind='use').delete()
            if entry.cash_tracked and entry.cash_net:
                # undo what this entry did to the main cash
                from app.utils.source_cash import entry_moves
                if parent_paid:
                    moves = entry_moves(entry.income, entry.expense, True, reverse=True)
                else:
                    moves = entry_moves(entry.income or ZERO, entry.expense or ZERO, False, reverse=True)
                _entry_cash(moves, entry.source_id, request.user,
                            'Income Source %s - %s (entry deleted)' % (entry.source.name, label))
            entry.delete()
    except ValidationError as exc:
        messages.error(request, 'Entry not deleted. ' + ' '.join(exc.messages))
        return _entry_back(request, source_id)
    messages.success(request, 'Entry of %s deleted.' % label)
    return _entry_back(request, source_id)


def _entry_back(request, source_id):
    nxt = request.POST.get('next', '')
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect('income_source_detail', pk=source_id)


# ----------------------------------------------------------------------------- parent due (child owes parent)
def _due_balances():
    """{source_id: what that child still owes its parent} - 'use' minus 'repay'."""
    out = {}
    for sid, kind, tot in ParentDue.objects.values_list('source_id', 'kind').annotate(t=Sum('amount')):
        out[sid] = out.get(sid, ZERO) + (tot if kind == 'use' else -tot)
    return out


def _parent_due_context(source, children_map, rows):
    """Child page: own balance + entries. Parent page: what each direct child owes it (and the total)."""
    balances = _due_balances()
    ctx = {'due_balance': balances.get(source.id, ZERO), 'own_pocket': source_cash.pocket_balance(source.id) if source.parent_id else ZERO, 'due_entries': [], 'due_kids': [], 'due_kids_total': ZERO}
    if source.parent_id:
        ctx['due_entries'] = list(ParentDue.objects.filter(source=source).select_related('created_by')[:100])
    kids = []
    for cid in children_map.get(source.id, []):
        bal = balances.get(cid, ZERO)
        if bal:
            kids.append({'source': rows[cid], 'balance': bal, 'pocket': source_cash.pocket_balance(cid)})
    kids.sort(key=lambda k: k['balance'], reverse=True)
    ctx['due_kids'] = kids
    ctx['due_kids_total'] = sum((k['balance'] for k in kids), ZERO)
    # Child: bika hua maal -> kitna parent ko wapas ban-ta hai. Parent: har child ka wapsi ke qabil hissa.
    ctx['recovery'] = recovery_for_source(source, balances.get(source.id, ZERO)) if source.parent_id else None
    for k in kids:
        k['repayable'] = recovery_for_source(k['source'], k['balance'])['repayable']
    ctx['due_kids_repayable'] = sum((k['repayable'] for k in kids), ZERO)
    return ctx


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_due_add(request, pk):
    """Haath se: parent ne child ko cash diya ('use') ya child ne parent ko wapas diya ('repay'). Asli cash transfer
    hai (child ka pocket <-> parent ka cash); income, expense aur profit nahi badalte."""
    source = get_object_or_404(IncomeSource, pk=pk)
    back = redirect('%s#parentdue' % reverse('income_source_detail', args=[source.pk]))
    if not source.parent_id:
        messages.error(request, 'Only a child source can owe its parent.')
        return back
    kind = 'repay' if request.POST.get('kind') == 'repay' else 'use'
    entry_date = _parse_date(request.POST.get('entry_date'), date.today())
    note = request.POST.get('note', '').strip()[:255]
    try:
        amount = _parse_amount(request.POST.get('amount'))
    except ValueError as exc:
        messages.error(request, str(exc))
        return back
    if not amount or amount <= 0:
        messages.error(request, 'Enter an amount greater than zero.')
        return back
    with transaction.atomic():
        balance = _due_balances().get(source.id, ZERO)
        if kind == 'repay' and amount > balance:
            messages.error(request, 'Parent ko sirf Rs. %s dena baqi hai - Rs. %s wapas nahi ho sakte.' % (balance, amount))
            return back
        # Haath se likhi hui rows asli transfer hain: wapsi = child ke cash se parent ke cash mein; 'use' =
        # parent ne child ko cash diya (parent ke cash se child ke pocket mein). Kam paise par kuch save nahi hota.
        try:
            if kind == 'repay':
                source_cash.child_pays_parent(source, amount, request.user,
                                              'Parent ko wapsi: %s%s' % (source.name, (' - ' + note) if note else ''))
            else:
                source_cash.parent_gives_child(source, amount, request.user,
                                               'Parent ne cash diya: %s%s' % (source.name, (' - ' + note) if note else ''))
        except ValidationError as exc:
            messages.error(request, 'Save nahi hua. ' + ' '.join(exc.messages))
            return back
        ParentDue.objects.create(source=source, entry_date=entry_date, kind=kind, amount=amount,
                                 note=note, created_by=request.user, cash_moved=True)
    if kind == 'use':
        messages.success(request, 'Parent ne cash diya: Rs. %s (%s ke cash mein aaye, wapas dena hoga).' % (amount, source.name))
    else:
        messages.success(request, 'Parent ko wapas diya: Rs. %s (%s ke cash se parent ke cash mein).' % (amount, source.name))
    return back


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_due_delete(request, pk):
    """Delete one entry - only if what the child owes stays at zero or more. Asli transfer wali row ka cash bhi ulta."""
    entry = get_object_or_404(ParentDue, pk=pk)
    source_id = entry.source_id
    back = redirect('%s#parentdue' % reverse('income_source_detail', args=[source_id]))
    with transaction.atomic():
        balance = _due_balances().get(source_id, ZERO)
        if balance - entry.signed < 0:
            messages.error(request, 'Delete nahi ho sakta: dena baqi zero se neeche chala jayega. Pehle baad ki wapsi delete karein.')
            return back
        if entry.cash_moved:
            # asli transfer ulta: balance minus ho to ValidationError aur kuch delete nahi hota
            try:
                src = entry.source
                if entry.kind == 'repay':
                    source_cash.parent_gives_child(src, entry.amount, request.user, 'Wapsi ulti ki: %s' % src.name,
                                                   pocket_origin='adjust', parent_origin='adjust')
                else:
                    source_cash.child_pays_parent(src, entry.amount, request.user, 'Parent ka cash ulta: %s' % src.name,
                                                  pocket_origin='adjust', parent_origin='adjust')
            except ValidationError as exc:
                messages.error(request, 'Delete nahi hua. ' + ' '.join(exc.messages))
                return back
        entry.delete()
    messages.success(request, 'Entry deleted.')
    return back


# ----------------------------------------------------------------------------- source-se-source udhaar (Part B)
def _loan_pair_rows(lender_id, borrower_id):
    """Is jore ke saare SourceDue rows (purane pehle): [(id, lender, borrower, kind, amount)]."""
    return list(SourceDue.objects.filter(lender_id=lender_id, borrower_id=borrower_id)
                .order_by('entry_date', 'id').values_list('id', 'lender_id', 'borrower_id', 'kind', 'amount'))


def _loan_money(value):
    return '{:,.2f}'.format(value)


def _loan_context(source, rows):
    """Source page ka 'Dena-Lena' tab: kis ne kis se kitna liya / lena hai, form ke sources, aakhri 50 entries.
    rows = {id: IncomeSource} (_load_tree). Sab sources ka SourceDue ek hi query se."""
    all_due = list(SourceDue.objects.select_related('created_by').order_by('entry_date', 'id'))
    tuples = [(d.lender_id, d.borrower_id, d.kind, d.amount) for d in all_due]
    summ = source_due.summary(tuples, source.pk)
    parent_of = {i: s.parent_id for i, s in rows.items()}
    has_balance = {i for i, _a in summ['owed_by']} | {i for i, _a in summ['owed_to']}
    active = [i for i, s in sorted(rows.items(), key=lambda kv: kv[1].name.lower()) if s.is_active or i in has_balance]
    owed_here = dict(summ['owed_by'])
    partners = [{'source': rows[i], 'owed': owed_here.get(i, ZERO)} for i in source_due.partners(source.pk, active, parent_of)]
    mine = [d for d in all_due if source.pk in (d.lender_id, d.borrower_id)]
    ledger = []
    for d in sorted(mine, key=lambda x: (x.entry_date, x.pk), reverse=True)[:50]:
        borrowed = d.borrower_id == source.pk                # is source ne liya / wapas diya
        other = rows.get(d.lender_id if borrowed else d.borrower_id)
        if d.kind == 'lend':
            label = 'Udhaar liya' if borrowed else 'Udhaar diya'
        else:
            label = 'Wapas diya' if borrowed else 'Wapsi mili'
        ledger.append({'entry': d, 'other': other, 'label': label, 'cash_in': (d.kind == 'lend') == borrowed})
    return {
        'loan_by': [{'source': rows[i], 'amount': a} for i, a in summ['owed_by'] if i in rows],
        'loan_to': [{'source': rows[i], 'amount': a} for i, a in summ['owed_to'] if i in rows],
        'loan_by_total': summ['owed_by_total'], 'loan_to_total': summ['owed_to_total'],
        'loan_banner': source_due.banner_lines(summ['owed_by_total'], summ['owed_to_total']),
        'loan_partners': partners, 'loan_ledger': ledger,
        'loan_cash': source_cash.source_cash_balance(source.pk),
    }


def _loan_dashboard(rows):
    """Dashboard ka chhota card: sources ke beech kul udhaar (kul dena = kul wasool, ek hi raqam) aur jore."""
    tuples = list(SourceDue.objects.values_list('lender_id', 'borrower_id', 'kind', 'amount'))
    pair_list = [{'lender': rows[l], 'borrower': rows[b], 'amount': a}
                 for l, b, a in source_due.pairs(tuples) if l in rows and b in rows]
    total_due, total_recv = source_due.totals(tuples)
    return {'loan_pairs': pair_list, 'loan_total_due': total_due, 'loan_total_recv': total_recv}


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_loan_add(request, pk):
    """Borrower (is page ka source) ke page se: 'Udhaar liya' (kind=lend: lender se paisa aaya) ya 'Wapas diya'
    (kind=repay: lender ko paisa gaya). Asli cash transfer hota hai (source_cash.transfer_cash); income, expense aur
    profit nahi badalte (D12). Parent <-> child jora yahan se nahi (ParentDue se). Kam paise par kuch save nahi hota."""
    borrower = get_object_or_404(IncomeSource, pk=pk)
    back = redirect('%s#loans' % reverse('income_source_detail', args=[borrower.pk]))
    kind = 'repay' if request.POST.get('kind') == 'repay' else 'lend'
    try:
        lender_id = int(request.POST.get('lender') or 0)
    except ValueError:
        lender_id = 0
    parent_of = dict(IncomeSource.objects.values_list('id', 'parent_id'))
    err = source_due.pair_error(lender_id, borrower.pk, parent_of)
    if err:
        messages.error(request, err)
        return back
    entry_date = _parse_date(request.POST.get('entry_date'), date.today())
    note = request.POST.get('note', '').strip()[:255]
    try:
        amount = _parse_amount(request.POST.get('amount'))
    except ValueError as exc:
        messages.error(request, str(exc))
        return back
    if not amount or amount <= 0:
        messages.error(request, 'Raqam zero se zyada likhein.')
        return back
    with transaction.atomic():
        locked = {s.pk: s for s in IncomeSource.objects.select_for_update().filter(pk__in=[lender_id, borrower.pk])}
        lender = locked.get(lender_id)
        if lender is None:
            messages.error(request, 'Dene wala source nahi mila.')
            return back
        extra = (' - ' + note) if note else ''
        try:
            if kind == 'lend':
                source_cash.transfer_cash(lender.pk, borrower.pk, amount, request.user,
                                          'Udhaar: %s ne %s se liye%s' % (borrower.name, lender.name, extra), 'loan')
            else:
                rows = [(l, b, k, a) for _i, l, b, k, a in _loan_pair_rows(lender.pk, borrower.pk)]
                owed = source_due.pair_balance(rows, lender.pk, borrower.pk)
                cash = source_cash.source_cash_balance(borrower.pk)
                bad = source_due.repay_error(amount, owed, cash, borrower.name)
                if bad:
                    messages.error(request, 'Save nahi hua. ' + bad)
                    return back
                source_cash.transfer_cash(borrower.pk, lender.pk, amount, request.user,
                                          'Udhaar wapsi: %s ne %s ko wapas diye%s' % (borrower.name, lender.name, extra),
                                          'loan_repay')
        except ValidationError as exc:
            messages.error(request, 'Save nahi hua. ' + ' '.join(exc.messages))
            return back
        SourceDue.objects.create(lender=lender, borrower=borrower, kind=kind, amount=amount, entry_date=entry_date,
                                 note=note, created_by=request.user)
    if kind == 'lend':
        messages.success(request, '%s ne %s se Rs. %s liye (%s ke cash mein aaye, wapas dena hoga).'
                         % (borrower.name, lender.name, _loan_money(amount), borrower.name))
    else:
        messages.success(request, 'Rs. %s %s ko wapas hue (%s ke cash se %s ke cash mein).'
                         % (_loan_money(amount), lender.name, borrower.name, lender.name))
    return back


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_loan_delete(request, pk):
    """Galti theek karna: ek udhaar / wapsi row hatao aur uska asli transfer ulta karo. Sirf tab jab us jore ka baqi
    dena kisi bhi mauqe par zero se neeche na jaye aur ulta transfer ho sake (paisa maujood ho); warna saaf message."""
    entry = get_object_or_404(SourceDue, pk=pk)
    back = redirect('%s#loans' % reverse('income_source_detail', args=[entry.borrower_id]))
    with transaction.atomic():
        list(IncomeSource.objects.select_for_update().filter(pk__in=[entry.lender_id, entry.borrower_id]))
        rows = _loan_pair_rows(entry.lender_id, entry.borrower_id)
        index = next((i for i, r in enumerate(rows) if r[0] == entry.pk), None)
        if index is None:
            messages.error(request, 'Entry pehle hi hat chuki hai.')
            return back
        if not source_due.deletable([r[1:] for r in rows], index):
            messages.error(request, 'Delete nahi ho sakta: baqi dena zero se neeche chala jayega. Pehle baad ki wapsi delete karein.')
            return back
        lender, borrower = entry.lender, entry.borrower
        text = 'Udhaar ulta kiya: %s / %s' % (borrower.name, lender.name)
        try:
            if entry.kind == 'lend':                 # liya hua paisa wapas lender ko
                source_cash.transfer_cash(borrower.pk, lender.pk, entry.amount, request.user, text, 'adjust')
            else:                                    # di hui wapsi wapas borrower ko
                source_cash.transfer_cash(lender.pk, borrower.pk, entry.amount, request.user, text, 'adjust')
        except ValidationError as exc:
            messages.error(request, 'Delete nahi hua. ' + ' '.join(exc.messages))
            return back
        entry.delete()
    messages.success(request, 'Entry delete ho gayi, cash aur dena purani halat par.')
    return back


# ----------------------------------------------------------------------------- saving (manual)
@login_required
@perm_required('manage_income_sources')
@require_POST
def income_saving_add(request, pk):
    """Saving jama = cash leaves the main Cash Balance into this source's saving.
    Saving nikalo = it comes back into the main cash. Cannot take out more than the saving balance."""
    source = get_object_or_404(IncomeSource, pk=pk)
    kind = 'out' if request.POST.get('kind') == 'out' else 'in'
    entry_date = _parse_date(request.POST.get('entry_date'), date.today())
    note = request.POST.get('note', '').strip()[:255]
    try:
        amount = _parse_amount(request.POST.get('amount'))
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect('income_source_detail', pk=source.pk)
    if not amount or amount <= 0:
        messages.error(request, 'Enter an amount greater than zero.')
        return redirect('income_source_detail', pk=source.pk)
    try:
        with transaction.atomic():
            balance = _saving_own().get(source.id, ZERO)
            if kind == 'out' and amount > balance:
                messages.error(request, 'Saving balance is only Rs. %s - cannot take out Rs. %s.' % (balance, amount))
                return redirect('income_source_detail', pk=source.pk)
            SavingEntry.objects.create(source=source, entry_date=entry_date, kind=kind, amount=amount,
                                       note=note, created_by=request.user, cash_tracked=True)
            _cash_move(amount, kind == 'out', request.user,
                       'Income Source %s - saving %s' % (source.name, 'nikala' if kind == 'out' else 'jama'),
                       source_id=source.id, origin='saving')
    except ValidationError as exc:
        messages.error(request, 'Saving not added. ' + ' '.join(exc.messages))
        return redirect('income_source_detail', pk=source.pk)
    messages.success(request, 'Saving %s: Rs. %s (%s updated).' % ('added' if kind == 'in' else 'taken out', amount, _cash_name(source)))
    return redirect('income_source_detail', pk=source.pk)


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_saving_delete(request, pk):
    """Delete a saving entry (its cash move is undone) - only if the saving balance stays at zero or more."""
    entry = get_object_or_404(SavingEntry, pk=pk)
    source_id = entry.source_id
    try:
        with transaction.atomic():
            balance = _saving_own().get(source_id, ZERO)
            if balance - entry.signed < 0:
                messages.error(request, 'Cannot delete: the saving balance would go below zero. Delete the later withdrawals first.')
                return redirect('income_source_detail', pk=source_id)
            if entry.cash_tracked:
                _cash_move(entry.amount, entry.kind == 'in', request.user,
                           'Income Source %s - saving entry deleted' % entry.source.name,
                           source_id=entry.source_id, origin='saving')
            entry.delete()
    except ValidationError as exc:
        messages.error(request, 'Entry not deleted. ' + ' '.join(exc.messages))
        return redirect('income_source_detail', pk=source_id)
    messages.success(request, 'Saving entry deleted (%s updated).' % _cash_name(entry.source))
    return redirect('income_source_detail', pk=source_id)


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_saving_target(request, pk):
    """Set (or clear) the saving goal of a source: an amount and an optional date."""
    source = get_object_or_404(IncomeSource, pk=pk)
    raw = (request.POST.get('saving_target') or '').strip()
    if not raw:
        source.saving_target, source.saving_target_date = None, None
        source.save(update_fields=['saving_target', 'saving_target_date', 'updated_at'])
        messages.success(request, 'Saving target removed.')
        return redirect('income_source_detail', pk=source.pk)
    try:
        amount = _parse_amount(raw)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect('income_source_detail', pk=source.pk)
    if not amount or amount <= 0:
        messages.error(request, 'Target must be greater than zero.')
        return redirect('income_source_detail', pk=source.pk)
    when = None
    if (request.POST.get('saving_target_date') or '').strip():
        when = _parse_date(request.POST.get('saving_target_date'), None)
    source.saving_target, source.saving_target_date = amount, when
    source.save(update_fields=['saving_target', 'saving_target_date', 'updated_at'])
    messages.success(request, 'Saving target set: Rs. %s.' % amount)
    return redirect('income_source_detail', pk=source.pk)


# ----------------------------------------------------------------------------- reports (monthly, compare, saving)
def _month_bounds(y, m):
    first = date(y, m, 1)
    nxt = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    return first, nxt - timedelta(days=1)


def _pct(change, base):
    return None if not base else (change * 100 / abs(base)).quantize(Decimal('0.1'))


def _report_data(year, month):
    """Everything the report page and its Excel / PDF files show, as plain numbers."""
    rows, children_map, _ = _load_tree()
    names = {i: s.name for i, s in rows.items()}
    c_start, c_end = _month_bounds(year, month)
    py, pm = (year, month - 1) if month > 1 else (year - 1, 12)
    p_start, p_end = _month_bounds(py, pm)
    y_start, y_end = date(year, 1, 1), date(year, 12, 31)

    by_day = _own_by_day(min(y_start, p_start), y_end)
    per_month, cur_own, prev_own = {}, {}, {}
    for (sid, d), (inc, exp) in by_day.items():
        i, e = per_month.get((d.year, d.month), (ZERO, ZERO))
        per_month[(d.year, d.month)] = (i + inc, e + exp)
        bucket = cur_own if c_start <= d <= c_end else prev_own if p_start <= d <= p_end else None
        if bucket is not None:
            i, e = bucket.get(sid, (ZERO, ZERO))
            bucket[sid] = (i + inc, e + exp)

    months = []
    for m in range(1, 13):
        inc, exp = per_month.get((year, m), (ZERO, ZERO))
        months.append({'label': '%s %d' % (month_abbr[m], year), 'income': inc, 'expense': exp, 'profit': inc - exp})

    cur_tot, prev_tot = tree.rollup(children_map, cur_own), tree.rollup(children_map, prev_own)
    compare = []
    for sid, depth in tree.flatten_tree(children_map, names):
        ci, ce = cur_tot.get(sid, (ZERO, ZERO))
        pi, pe = prev_tot.get(sid, (ZERO, ZERO))
        if not rows[sid].is_active and not (ci or ce or pi or pe):
            continue
        change = (ci - ce) - (pi - pe)
        compare.append({'name': names[sid], 'depth': depth, 'cur_income': ci, 'cur_expense': ce, 'cur_profit': ci - ce,
                        'prev_income': pi, 'prev_expense': pe, 'prev_profit': pi - pe,
                        'change': change, 'pct': _pct(change, pi - pe)})

    # saving: jama / nikala by month of the year, plus the balance of every source
    opening, per_sv = ZERO, {}
    for d, kind, amt in SavingEntry.objects.filter(entry_date__lte=y_end).values_list('entry_date', 'kind', 'amount'):
        signed = amt if kind == 'in' else -amt
        if d < y_start:
            opening += signed
        else:
            j, n = per_sv.get(d.month, (ZERO, ZERO))
            per_sv[d.month] = (j + amt, n) if kind == 'in' else (j, n + amt)
    saving_months, running = [], opening
    for m in range(1, 13):
        j, n = per_sv.get(m, (ZERO, ZERO))
        running += j - n
        saving_months.append({'label': '%s %d' % (month_abbr[m], year), 'jama': j, 'nikala': n, 'net': j - n,
                              'balance': running})
    sav_own = _saving_own()
    sav_total = _saving_rollup(children_map, sav_own)
    sav_sources = []
    for sid, depth in tree.flatten_tree(children_map, names):
        bal, src = sav_total.get(sid, ZERO), rows[sid]
        if not (bal or src.saving_target):
            continue
        tgt = src.saving_target
        sav_sources.append({'name': names[sid], 'depth': depth, 'balance': bal, 'target': tgt,
                            'pct': min(int(sav_own.get(sid, ZERO) * 100 / tgt), 100) if tgt else None})
    return {
        'company': _company(), 'year': year, 'month': month,
        'cur_label': '%s %d' % (month_abbr[month], year), 'prev_label': '%s %d' % (month_abbr[pm], py),
        'months': months, 'compare': compare,
        'saving': {'opening': opening, 'closing': running, 'months': saving_months, 'sources': sav_sources},
    }


@login_required
@perm_required('view_income_sources')
def income_reports(request):
    today = date.today()
    try:
        year = int(request.GET.get('year') or today.year)
        month = int(request.GET.get('month') or (today.month if year == today.year else 12))
    except ValueError:
        year, month = today.year, today.month
    if not (2000 <= year <= 2100):
        year = today.year
    if not (1 <= month <= 12):
        month = today.month
    data = _report_data(year, month)

    fmt = request.GET.get('fmt')
    if fmt in ('xlsx', 'pdf'):
        if fmt == 'xlsx':
            body, ctype = income_report_export.build_xlsx(data), \
                'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        else:
            body, ctype = income_report_export.build_pdf(data), 'application/pdf'
        resp = HttpResponse(body, content_type=ctype)
        resp['Content-Disposition'] = 'attachment; filename="income_sources_%d_%02d.%s"' % (year, month, fmt)
        return resp

    f = float
    chart = {
        'labels': [m['label'][:3] for m in data['months']],
        'income': [f(m['income']) for m in data['months']],
        'expense': [f(m['expense']) for m in data['months']],
        'profit': [f(m['profit']) for m in data['months']],
        'src_labels': [r['name'] for r in data['compare']][:15],
        'src_cur': [f(r['cur_profit']) for r in data['compare']][:15],
        'src_prev': [f(r['prev_profit']) for r in data['compare']][:15],
        'sv_jama': [f(m['jama']) for m in data['saving']['months']],
        'sv_nikala': [f(m['nikala']) for m in data['saving']['months']],
        'sv_balance': [f(m['balance']) for m in data['saving']['months']],
        'cur_label': data['cur_label'], 'prev_label': data['prev_label'],
    }
    year_inc = sum((m['income'] for m in data['months']), ZERO)
    year_exp = sum((m['expense'] for m in data['months']), ZERO)
    context = {
        'company_name': data['company'], 'data': data, 'chart': chart,
        'year': year, 'month': month,
        'month_choices': [(m, month_abbr[m]) for m in range(1, 13)],
        'year_totals': _money_row(year_inc, year_exp),
        'saving_year_jama': sum((m['jama'] for m in data['saving']['months']), ZERO),
        'saving_year_nikala': sum((m['nikala'] for m in data['saving']['months']), ZERO),
    }
    return render(request, 'income_sources/reports.html', context)


# ----------------------------------------------------------------------------- services (service income)
def _service_back(source_id):
    return redirect('%s#services' % reverse('income_source_detail', args=[source_id]))


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_service_add(request, pk):
    """A service given by a manual source. Money received goes into the main Cash, the rest is the customer's
    baqi. Cost (parts / labour paid in cash) comes out of the main Cash."""
    source = get_object_or_404(IncomeSource, pk=pk)
    if source.link_type != 'manual':
        messages.error(request, 'Services can only be added to a manual source (this one is automatic).')
        return _service_back(source.pk)
    name = request.POST.get('service_name', '').strip()[:120]
    note = request.POST.get('note', '').strip()[:255]
    when = _parse_date(request.POST.get('entry_date'), date.today())
    try:
        amount = _parse_amount(request.POST.get('amount'))
        received = _parse_amount(request.POST.get('received')) or ZERO
        cost = _parse_amount(request.POST.get('cost')) or ZERO
    except ValueError as exc:
        messages.error(request, str(exc))
        return _service_back(source.pk)
    customer = None
    if request.POST.get('customer'):
        customer = Customer.objects.filter(pk=request.POST.get('customer')).first()
    if not name:
        messages.error(request, 'Enter the service name.')
    elif not amount or amount <= 0:
        messages.error(request, 'Enter the service amount (more than zero).')
    elif received > amount:
        messages.error(request, 'Received amount cannot be more than the service amount.')
    elif received < amount and customer is None:
        messages.error(request, 'Choose a customer for the unpaid (baqi) part, or mark it fully received.')
    else:
        try:
            with transaction.atomic():
                svc = ServiceIncome.objects.create(source=source, entry_date=when, service_name=name, customer=customer,
                                                   amount=amount, cost=cost, note=note, created_by=request.user)
                label = 'Income Source %s - service %s' % (source.name, name)
                if received > 0:
                    ServicePayment.objects.create(service=svc, pay_date=when, amount=received,
                                                  note='Received with the service', created_by=request.user)
                    _cash_move(received, True, request.user, label + ' (received)',
                               source_id=source.id, origin='service')
                _cash_move(cost, False, request.user, label + ' (cost)', source_id=source.id, origin='service_cost')
        except ValidationError as exc:
            messages.error(request, 'Service not saved. ' + ' '.join(exc.messages))
            return _service_back(source.pk)
        messages.success(request, 'Service added: Rs. %s (baqi Rs. %s).' % (amount, amount - received))
    return _service_back(source.pk)


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_service_payment(request, pk):
    """Money received later for a service (reduces the customer's baqi, goes into the main Cash)."""
    svc = get_object_or_404(ServiceIncome.objects.select_related('source'), pk=pk)
    try:
        amount = _parse_amount(request.POST.get('amount'))
    except ValueError as exc:
        messages.error(request, str(exc))
        return _service_back(svc.source_id)
    paid = svc.payments.aggregate(t=Sum('amount'))['t'] or ZERO
    when = _parse_date(request.POST.get('pay_date'), date.today())
    if not amount or amount <= 0:
        messages.error(request, 'Enter an amount more than zero.')
    elif amount > svc.amount - paid:
        messages.error(request, 'Only Rs. %s is baqi on this service.' % (svc.amount - paid))
    else:
        try:
            with transaction.atomic():
                ServicePayment.objects.create(service=svc, pay_date=when, amount=amount,
                                              note=request.POST.get('note', '').strip()[:255], created_by=request.user)
                _cash_move(amount, True, request.user,
                           'Income Source %s - service %s (payment)' % (svc.source.name, svc.service_name),
                           source_id=svc.source_id, origin='service')
        except ValidationError as exc:
            messages.error(request, 'Payment not saved. ' + ' '.join(exc.messages))
            return _service_back(svc.source_id)
        messages.success(request, 'Payment received: Rs. %s (%s updated).' % (amount, _cash_name(svc.source)))
    return _service_back(svc.source_id)


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_service_payment_delete(request, pk):
    pay = get_object_or_404(ServicePayment.objects.select_related('service__source'), pk=pk)
    svc = pay.service
    try:
        with transaction.atomic():
            _cash_move(pay.amount, False, request.user,
                       'Income Source %s - service %s (payment deleted)' % (svc.source.name, svc.service_name),
                       source_id=svc.source_id, origin='service')
            pay.delete()
    except ValidationError as exc:
        messages.error(request, 'Not deleted. ' + ' '.join(exc.messages))
        return _service_back(svc.source_id)
    messages.success(request, 'Payment deleted (%s updated).' % _cash_name(svc.source))
    return _service_back(svc.source_id)


@login_required
@perm_required('manage_income_sources')
def income_service_delete(request, pk):
    """Delete a service: what was received goes back out of the main Cash, the cost comes back in.
    A GET (old cached page / link) shows a confirm page instead of a 405; the delete itself is POST only."""
    svc = get_object_or_404(ServiceIncome.objects.select_related('source'), pk=pk)
    source_id = svc.source_id
    if request.method != 'POST':
        paid = svc.payments.aggregate(t=Sum('amount'))['t'] or ZERO
        return render(request, 'income_sources/service_delete_confirm.html',
                      {'svc': svc, 'source': svc.source, 'paid': paid})
    try:
        with transaction.atomic():
            paid = svc.payments.aggregate(t=Sum('amount'))['t'] or ZERO
            label = 'Income Source %s - service %s (deleted)' % (svc.source.name, svc.service_name)
            # Net effect on main cash: received money goes out, the cost comes back in. Cost is put in
            # first, so a service whose cost covers the gap does not fail on a momentary low balance.
            _cash_move(svc.cost, True, request.user, label, source_id=svc.source_id, origin='service_cost')
            _cash_move(paid, False, request.user, label, source_id=svc.source_id, origin='service')
            svc.payments.all().delete()
            svc.delete()
    except ValidationError as exc:
        messages.error(request, 'Service not deleted. ' + ' '.join(exc.messages))
        return _service_back(source_id)
    messages.success(request, 'Service deleted (%s updated).' % _cash_name(svc.source))
    return _service_back(source_id)


@login_required
@perm_required('view_income_sources')
def income_common_cash(request):
    """Where the Common cash (cash that belongs to no source) comes from: by type, and the entries behind it."""
    split = cash_split()
    detail = common_breakdown(split['common'], type_filter=request.GET.get('type', '').strip() or None)
    return render(request, 'income_sources/common_cash.html', {
        'company_name': _company(), 'main': split['main'], 'attributed': split['attributed'],
        'recorded': split['recorded'], 'd': detail,
        'pockets_total': source_cash.total_pockets(),
    })


def _with_reach(status, last_end):
    """Add the date / months the target is reached on to a fc.target_status() dict."""
    if status and status['days_to_reach']:
        status['reach_date'] = last_end + timedelta(days=status['days_to_reach'])
        status['reach_months'] = round(status['days_to_reach'] / fc.MONTH_DAYS, 1)
    return status


@login_required
@perm_required('manage_income_sources')
@require_POST
def income_forecast_target(request):
    """Set (or clear) the monthly profit target of the whole business (source empty) or of one source."""
    scenario = request.POST.get('scenario', 'trend')
    back = reverse('income_forecast') + ('?scenario=%s' % scenario if scenario in ('flat', 'trend', 'growth') else '')
    sid_raw = (request.POST.get('source') or '').strip()
    source = None
    if sid_raw:
        source = IncomeSource.objects.filter(pk=sid_raw).first() if sid_raw.isdigit() else None
        if source is None:
            messages.error(request, 'Source nahi mila.')
            return redirect(back)
    label = source.name if source else 'Kul'
    raw = (request.POST.get('monthly_target') or '').strip()
    existing = ProfitTarget.objects.filter(source=source).first()
    if not raw:                                                      # khali = target hata do
        if existing:
            existing.delete()
            messages.success(request, 'Target hata diya (%s).' % label)
        return redirect(back)
    try:
        amount = _parse_amount(raw)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect(back)
    if not amount or amount <= 0:
        messages.error(request, 'Target zero se zyada hona chahiye.')
        return redirect(back)
    if existing:
        existing.previous_target, existing.monthly_target, existing.updated_by = existing.monthly_target, amount, request.user
        existing.save(update_fields=['previous_target', 'monthly_target', 'updated_by', 'updated_at'])
    else:
        ProfitTarget.objects.create(source=source, monthly_target=amount, updated_by=request.user)
    messages.success(request, 'Profit target set (%s): Rs. %s mahina.' % (label, amount))
    return redirect(back)


@login_required
@perm_required('view_income_sources')
def income_forecast(request):
    """Profit ki raftaar aur 1 / 2 / 3 saal baad ka andaza (har source aur kul), pichhle poore mahinon se."""
    scenario = request.GET.get('scenario', 'trend')
    if scenario not in ('flat', 'trend', 'growth'):
        scenario = 'trend'
    # Roz naya: AAJ tak ka ROZ ka data (aaj ka din abhi adhoora ho sakta hai, phir bhi shamil hai). Kam az kam 1 din ka data kaafi hai.
    last_end = date.today()
    start = last_end - timedelta(days=fc.WINDOW - 1)

    rows, children_map, _ = _load_tree()
    names = {i: s.name for i, s in rows.items()}
    per_day = {}                                                    # {date: {source_id: (income, expense)}}
    for (sid, d), (inc, exp) in _own_by_day(start, last_end).items():
        per_day.setdefault(d, {})[sid] = (inc, exp)
    series = {sid: [0.0] * fc.WINDOW for sid in rows}
    top_ids = children_map.get(None, [])
    total_series = [0.0] * fc.WINDOW
    for d, own in per_day.items():
        k = (d - start).days
        if not 0 <= k < fc.WINDOW:
            continue
        tot = tree.rollup(children_map, own)
        for sid in rows:
            i, e = tot.get(sid, (ZERO, ZERO))
            series[sid][k] = float(i - e)                           # us din ka profit
        total_series[k] = sum(series[t][k] for t in top_ids)

    def pack(sid, label, depth, ser):
        a = fc.analyze(ser)
        return {'id': sid, 'name': label, 'depth': depth, 'a': a,
                'rows': a['scenarios'][scenario] if a else None}

    table = [pack(None, 'Kul (sab sources)', 0, total_series)]
    for sid, depth in tree.flatten_tree(children_map, names):
        if not rows[sid].is_active:
            continue
        table.append(pack(sid, names[sid], depth, series[sid]))
    total = table[0]['a']
    chart = fc.chart_data(total, last_end) if total else None

    # Profit targets (mahine ka) - database mein, sab users / devices ke liye ek jaise
    targets = {t.source_id: t for t in ProfitTarget.objects.all()}
    for row in table:
        t = targets.get(row['id'])
        row['target'] = None
        if t and row['a']:
            row['target'] = _with_reach(fc.target_status(row['a'], scenario, float(t.monthly_target)), last_end)
    first_day = last_end - timedelta(days=total['days_used'] - 1) if total else start
    target = table[0]['target']
    target_val = targets[None].monthly_target if None in targets else None
    target_options = [(None, 'Kul (sab sources)')] + [(sid, names[sid]) for sid, _ in tree.flatten_tree(children_map, names)
                                                       if rows[sid].is_active]
    target_rows = [{'id': sid, 'name': nm, 'value': targets[sid].monthly_target if sid in targets else None}
                   for sid, nm in target_options]
    return render(request, 'income_sources/forecast.html', {
        'company_name': _company(), 'table': table, 'total': total, 'scenario': scenario,
        'chart': chart, 'as_of': last_end, 'first_day': first_day, 'target': target, 'target_val': target_val, 'target_rows': target_rows,
        'scenario_names': [('flat', 'Mehfooz (abhi jitna)'), ('trend', 'Rujhan (trend)'), ('growth', 'Tez (mahine ki %)')],
    })


# ----------------------------------------------------------------------------- awaaz / chat assistant (sirf parhta hai)
def _asst_num(x):
    return float(Decimal(x or 0).quantize(Decimal('0.01')))


def _assistant_period(args, today):
    from ...utils import income_assistant as ia
    return ia.resolve_period(args.get('period'), today, args.get('start_date'), args.get('end_date'))


def _assistant_tool_sources_summary(args, today):
    start, end = _assistant_period(args, today)
    rows, children_map, _ = _load_tree()
    own = _sum_by_source(_own_by_day(start, end))
    totals = tree.rollup(children_map, own)
    out = []
    for s in sorted(rows.values(), key=lambda r: r.name.lower()):
        if not s.is_active:
            continue
        o_inc, o_exp = own.get(s.id, (ZERO, ZERO))
        t_inc, t_exp = totals.get(s.id, (ZERO, ZERO))
        out.append({'name': s.name, 'parent': rows[s.parent_id].name if s.parent_id in rows else None,
                    'link': s.link_type,
                    'own_income': _asst_num(o_inc), 'own_expense': _asst_num(o_exp), 'own_profit': _asst_num(tree.profit(o_inc, o_exp)),
                    'total_income': _asst_num(t_inc), 'total_expense': _asst_num(t_exp),
                    'total_profit': _asst_num(tree.profit(t_inc, t_exp))})
    return {'from': start.isoformat(), 'to': end.isoformat(), 'sources': out}


def _assistant_find_source(rows, name):
    q = (name or '').strip().lower()
    if not q:
        raise ValueError('source ka naam chahiye')
    exact = [s for s in rows.values() if s.name.lower() == q]
    found = exact or [s for s in rows.values() if q in s.name.lower()]
    if not found:
        raise ValueError('is naam ka source nahi mila: %s' % name)
    if len(found) > 1:
        raise ValueError('kai sources milte hain: %s' % ', '.join(sorted(s.name for s in found)[:8]))
    return found[0]


def _assistant_tool_daily_profit(args, today):
    start, end = _assistant_period(args, today)
    if (end - start).days > 91:
        raise ValueError('daily figures sirf 92 din tak ke liye hain')
    rows, children_map, _ = _load_tree()
    source = _assistant_find_source(rows, args.get('source_name'))
    id_set = set(tree.descendant_ids(children_map, source.id))
    days = {}
    for (sid, d), (i, e) in _own_by_day(start, end).items():
        if sid in id_set:
            si, se = days.get(d, (ZERO, ZERO))
            days[d] = (si + i, se + e)
    return {'source': source.name, 'from': start.isoformat(), 'to': end.isoformat(),
            'days': [{'date': d.isoformat(), 'income': _asst_num(i), 'expense': _asst_num(e), 'profit': _asst_num(tree.profit(i, e))}
                     for d, (i, e) in sorted(days.items())]}


def _assistant_tool_pending_entries(args, today):
    from django.db.models import Max
    from ...utils import income_assistant as ia

    day = ia.parse_date(args['day']) if args.get('day') else today
    rows, children_map, _ = _load_tree()
    manual = [s for s in rows.values() if s.is_active and not s.is_sales_linked]
    done = set(IncomeEntry.objects.filter(entry_date=day).values_list('source_id', flat=True))
    done |= set(ServiceIncome.objects.filter(entry_date=day).values_list('source_id', flat=True))
    last = {}
    for sid, m in IncomeEntry.objects.order_by().values_list('source_id').annotate(m=Max('entry_date')):
        last[sid] = m
    for sid, m in ServiceIncome.objects.order_by().values_list('source_id').annotate(m=Max('entry_date')):
        if sid not in last or m > last[sid]:
            last[sid] = m
    pending = []
    for s in sorted(manual, key=lambda r: r.name.lower()):
        has_kids = any(c in rows and rows[c].is_active for c in children_map.get(s.id, []))
        if s.id in done or (has_kids and s.id not in last):       # folder wale parent se entry nahi maangi jati
            continue
        pending.append({'name': s.name, 'last_entry': last[s.id].isoformat() if s.id in last else None})
    return {'day': day.isoformat(), 'pending': pending}


def _assistant_run_tool(name, args, today, user=None):
    from ...utils import business_tools
    if name in business_tools.TOOLS:
        return business_tools.run(name, args, today, user)
    tools = {'sources_summary': _assistant_tool_sources_summary,
             'daily_profit': _assistant_tool_daily_profit,
             'pending_entries': _assistant_tool_pending_entries}
    if name not in tools:
        raise ValueError('ye tool maujood nahi: %s' % name)
    return tools[name](args if isinstance(args, dict) else {}, today)


@login_required
@perm_required('view_income_sources')
@require_POST
def income_assistant_ask(request):
    """POST JSON {question, history:[{role,text}], voice:bool} -> {answer} ya {error}. Sirf parhta hai."""
    import json
    import os

    from django.conf import settings
    from django.http import JsonResponse
    from ...utils import income_assistant as ia

    try:
        data = json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Sawal samajh nahi aaya.'}, status=400)
    today = date.today()
    key = os.environ.get('GEMINI_API_KEY', '') or getattr(settings, 'GEMINI_API_KEY', '')
    model = os.environ.get('GEMINI_MODEL', '') or getattr(settings, 'GEMINI_MODEL', '') or ia.DEFAULT_MODEL
    try:
        answer = ia.run_chat(
            data.get('question'), data.get('history'), bool(data.get('voice')), today,
            run_tool=lambda name, args: _assistant_run_tool(name, args, today, request.user),
            call=lambda system, contents, tools: ia.ask_gemini(key, model, system, contents, tools))
    except ia.AssistantError as exc:
        return JsonResponse({'error': str(exc)})
    return JsonResponse({'answer': answer})
