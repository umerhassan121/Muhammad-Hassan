"""sales - part of views_vendor_api (split from the old single file; logic unchanged)."""

import csv
import io
import logging
import re

from datetime import datetime, time as dtime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.timezone import now
from ...models import Product, SaleOrder, SaleOrderItem
from ...vendor_commission import CENT, HUNDRED, commission_percent, vendor_earnings
from ..views_vendor_tools import DONE_STATUSES, OPEN_STATUSES, _analytics_data, _csv_safe

from .core import _err, vendor_api
from .dashboard import _money
from .orders import ORDERS_PAGE_SIZE, _order_json, _parse_page, _qty

from .. import vendor_counter

logger = logging.getLogger('app.customer.views_vendor_api')


SALES_PERIODS = {'today': ('Today', 1), 'week': ('7 days', 7), 'month': ('30 days', 30)}

SALES_MAX_DAYS = 366

SALES_DRILL_GROUPS = ('sales', 'all', 'done', 'open', 'cancelled')

SALES_EXPORT_MAX_ROWS = 5000

SALES_SLOW_ITEMS = 5

_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def _parse_date(raw):
    raw = (raw or '').strip()
    if not _DATE_RE.match(raw):
        return None
    try:
        return datetime.strptime(raw, '%Y-%m-%d').date()
    except ValueError:
        return None


def _sales_range(request):
    """?period=today|week|month|custom&from=YYYY-MM-DD&to=YYYY-MM-DD -> (range dict, None) ya (None, error response).

    Ghalat/khali period -> 'week'. custom mein aaj se aagay ki tareekh aaj par ruk jati hai; zyada se zyada 366 din.
    `end` exclusive hai (aakhri din ke agle din ka 00:00).
    """
    key = (request.GET.get('period') or 'week').strip().lower()
    today = timezone.localdate()
    if key == 'custom':
        f = _parse_date(request.GET.get('from'))
        t = _parse_date(request.GET.get('to'))
        if not f or not t:
            return None, _err('Enter valid start and end dates (YYYY-MM-DD).', 400, code='validation')
        if t > today:
            t = today
        if f > t:
            return None, _err('The start date must be before the end date.', 400, code='validation')
        if (t - f).days + 1 > SALES_MAX_DAYS:
            return None, _err('You can view at most 1 year (366 days) at a time.', 400,
                              code='validation')
        label = 'Selected period'
    else:
        if key not in SALES_PERIODS:
            key = 'week'
        label, days = SALES_PERIODS[key]
        f, t = today - timedelta(days=days - 1), today
    start = timezone.make_aware(datetime.combine(f, dtime.min))
    end = timezone.make_aware(datetime.combine(t + timedelta(days=1), dtime.min))
    return {'key': key, 'label': label, 'from': f, 'to': t, 'start': start, 'end': end,
            'days': (t - f).days + 1, 'today': today}, None


def _period_json(r):
    return {'key': r['key'], 'label': r['label'], 'from': r['from'].isoformat(), 'to': r['to'].isoformat(),
            'days': r['days']}


def _pay_group(method):
    """'cod' ya 'online' (_order_json wala usool: khali ya cod -> COD, baqi sab online)."""
    return 'cod' if (method or 'cod').strip().lower() in ('', 'cod') else 'online'


def _q2(v):
    return Decimal(v or 0).quantize(CENT, ROUND_HALF_UP)


def _share_json(sales, pct):
    """sale -> {sales, commission, net} (commission % ke hisab se, 2 decimal)."""
    sales = _q2(sales)
    commission = _q2(sales * Decimal(pct) / HUNDRED)
    return {'sales': _money(sales), 'commission': _money(commission), 'net': _money(sales - commission)}


def _profit_json(vendor, items, pct):
    """Profit sirf un items par jin ke product par purchase_rate bhara ho. Koi na ho to available=False (app 'N/A').

    gross = sale - (qty x purchase_rate); commission = us sale par commission %; net = gross - commission.
    """
    cost = covered_sales = Decimal('0')
    covered = 0
    rows = (items.filter(product__purchase_rate__isnull=False)
            .values_list('qty', 'total_amt', 'product__purchase_rate').iterator())
    for qty, total, rate in rows:
        covered += 1
        covered_sales += Decimal(total or 0)
        cost += Decimal(str(qty or 0)) * Decimal(rate)
    prods = Product.objects.filter(vendor=vendor, approval_status='approved')
    base = {'products_total': prods.count(),
            'products_with_rate': prods.filter(purchase_rate__isnull=False).count(),
            'items_covered': covered}
    if covered == 0:
        return dict(base, available=False, covered_sales=None, cost=None, gross=None, commission=None,
                    net=None, margin_percent=None)
    covered_sales, cost = _q2(covered_sales), _q2(cost)
    gross = covered_sales - cost
    commission = _q2(covered_sales * Decimal(pct) / HUNDRED)
    net = gross - commission
    margin = round(float(net * HUNDRED / covered_sales), 1) if covered_sales else None
    return dict(base, available=True, covered_sales=_money(covered_sales), cost=_money(cost), gross=_money(gross),
                commission=_money(commission), net=_money(net), margin_percent=margin)


def _slow_products(vendor, sold):
    """Approved + active products jo kam bike (0 bikri walay pehle). sold = {product_id: qty}."""
    rows = list(Product.objects.filter(vendor=vendor, approval_status='approved', is_active=True)
                .order_by().values_list('id', 'name'))
    rows.sort(key=lambda r: (float(sold.get(r[0]) or 0), r[1].lower()))
    return [{'product_id': pid, 'name': name, 'qty': _qty(sold.get(pid) or 0)}
            for pid, name in rows[:SALES_SLOW_ITEMS]]


@vendor_api(['GET'])
def api_sales(request, profile):
    """GET /api/vendor/sales/?period=today|week|month|custom&from=&to=

    Summary (sale, orders, avg, commission, net), COD vs Online, profit (purchase rate wale products par),
    din wise chart, top 10 aur kam chalne wale products. Sirf is vendor ka data.
    """
    r, bad = _sales_range(request)
    if bad:
        return bad
    vendor = profile.vendor
    data = _analytics_data(vendor, profile, r['from'], r['to'], r['start'], end=r['end'])
    pct = commission_percent(profile)
    sales = data['sales']
    commission = _q2(sales - data['est_share'])

    live = (SaleOrder.objects.filter(vendor=vendor, order_date__gte=r['start'], order_date__lt=r['end'])
            .exclude(status='cancelled'))
    items = SaleOrderItem.objects.filter(order__in=live)

    pay = {'cod': {'orders': 0, 'sales': Decimal('0')}, 'online': {'orders': 0, 'sales': Decimal('0')}}
    for row in (items.order_by().values('order__payment_method')
                .annotate(total=Sum('total_amt'), n=Count('order', distinct=True))):
        g = pay[_pay_group(row['order__payment_method'])]
        g['orders'] += row['n']
        g['sales'] += Decimal(row['total'] or 0)
    payments = {k: dict(_share_json(v['sales'], pct), orders=v['orders']) for k, v in pay.items()}

    sold = dict(items.order_by().values_list('product_id').annotate(q=Sum('qty')))
    top = [{'product_id': t['product_id'], 'name': t['product__name'] or '', 'qty': _qty(t['qty']),
            'sales': _money(t['total']), 'pct': t['pct']} for t in data['top']]

    return JsonResponse({
        'ok': True,
        'generated_at': now().isoformat(),
        'period': _period_json(r),
        'commission_percent': _money(pct),
        'summary': {
            'orders': data['total_orders'], 'done': data['done'], 'open': data['open_orders'],
            'cancelled': data['cancelled'], 'cancel_rate': data['cancel_rate'],
            'sales': _money(sales), 'units': _qty(data['units']), 'avg_order': _money(data['avg_order']),
            'commission': _money(commission), 'net': _money(data['est_share']),
        },
        'payments': payments,
        'counter': vendor_counter.summary(vendor, r['start'], r['end']),
        'profit': _profit_json(vendor, items, pct),
        'chart': [{'date': d['date'].isoformat(), 'label': d['date'].strftime('%d %b'),
                   'sales': _money(d['total']), 'orders': d['orders']} for d in data['days']],
        'top': top,
        'slow': _slow_products(vendor, sold),
        'lifetime': _lifetime_json(vendor),
    })


def _lifetime_json(vendor):
    e = vendor_earnings(vendor)
    return {'units': _qty(e['units']), 'sales': _money(e['sales']), 'commission': _money(e['commission']),
            'payable': _money(e['payable'])}


@vendor_api(['GET'])
def api_sales_statement(request, profile):
    """GET /api/vendor/sales/statement/?period=...  Din wise kamayi (sirf mukammal orders: delivered/invoiced).

    Har din: orders, sale, commission, vendor ko milne wali raqam. Naya din pehle. `lifetime` = ab tak ka poora hisaab.
    """
    r, bad = _sales_range(request)
    if bad:
        return bad
    vendor = profile.vendor
    pct = commission_percent(profile)
    items = SaleOrderItem.objects.filter(order__vendor=vendor, order__status__in=DONE_STATUSES,
                                         order__order_date__gte=r['start'], order__order_date__lt=r['end'])
    rows = (items.annotate(d=TruncDate('order__order_date')).order_by().values('d')
            .annotate(total=Sum('total_amt'), n=Count('order', distinct=True)))
    days = []
    tot_sales = Decimal('0')
    tot_orders = 0
    for row in sorted(rows, key=lambda x: x['d'], reverse=True):
        tot_sales += Decimal(row['total'] or 0)
        tot_orders += row['n']
        days.append(dict(_share_json(row['total'], pct), date=row['d'].isoformat(), orders=row['n']))
    return JsonResponse({
        'ok': True,
        'generated_at': now().isoformat(),
        'period': _period_json(r),
        'commission_percent': _money(pct),
        'note': 'Completed (delivered) orders only. Commission/net based on the commission %.',
        'total': dict(_share_json(tot_sales, pct), orders=tot_orders),
        'days': days,
        'counter_days': vendor_counter.days(vendor, r['start'], r['end']),
        'lifetime': _lifetime_json(vendor),
    })


@vendor_api(['GET'])
def api_sales_orders(request, profile):
    """GET /api/vendor/sales/orders/?period=...&group=sales|all|done|open|cancelled&day=YYYY-MM-DD&payment=cod|online&page=

    Sales ke number par tap karne par us hisaab ke orders (drill-down). Order ka JSON `orders` list wala hi hai.
    group: sales (cancelled ke baghair - sale wala hisaab, default), all, done, open, cancelled.
    """
    r, bad = _sales_range(request)
    if bad:
        return bad
    vendor = profile.vendor
    group = (request.GET.get('group') or 'sales').strip().lower()
    if group not in SALES_DRILL_GROUPS:
        group = 'sales'
    qs = SaleOrder.objects.filter(vendor=vendor, order_date__gte=r['start'], order_date__lt=r['end'])
    if group == 'sales':
        qs = qs.exclude(status='cancelled')
    elif group == 'done':
        qs = qs.filter(status__in=DONE_STATUSES)
    elif group == 'open':
        qs = qs.filter(status__in=OPEN_STATUSES)
    elif group == 'cancelled':
        qs = qs.filter(status='cancelled')

    raw_day = (request.GET.get('day') or '').strip()
    day = None
    if raw_day:
        day = _parse_date(raw_day)
        if not day:
            return _err('Enter a valid date for the day (YYYY-MM-DD).', 400, code='validation')
        d0 = timezone.make_aware(datetime.combine(day, dtime.min))
        qs = qs.filter(order_date__gte=d0, order_date__lt=d0 + timedelta(days=1))

    payment = (request.GET.get('payment') or '').strip().lower()
    cod_q = Q(payment_method__iexact='cod') | Q(payment_method='')
    if payment == 'cod':
        qs = qs.filter(cod_q)
    elif payment == 'online':
        qs = qs.exclude(cod_q)
    else:
        payment = ''

    page = _parse_page(request.GET.get('page'))
    total = qs.count()
    qs = (qs.select_related('customer', 'delivery_info__rider').prefetch_related('items__product')
          .order_by('-order_date', '-pk'))
    start = (page - 1) * ORDERS_PAGE_SIZE
    rows = list(qs[start:start + ORDERS_PAGE_SIZE + 1])
    has_more = len(rows) > ORDERS_PAGE_SIZE
    rows = rows[:ORDERS_PAGE_SIZE]
    return JsonResponse({
        'ok': True, 'period': _period_json(r), 'group': group, 'day': day.isoformat() if day else '',
        'payment': payment, 'page': page, 'has_more': has_more, 'count': total,
        'orders': [_order_json(o) for o in rows],
    })


def _export_rows(vendor, r, pct):
    """Export ke liye (order, items_total, commission, net) - cancelled order par commission/net 0."""
    qs = (SaleOrder.objects.filter(vendor=vendor, order_date__gte=r['start'], order_date__lt=r['end'])
          .select_related('customer').prefetch_related('items').order_by('-order_date', '-pk'))
    out = []
    for o in qs[:SALES_EXPORT_MAX_ROWS]:
        items = list(o.items.all())
        total = _q2(sum((i.total_amt for i in items), Decimal('0')))
        if o.status == 'cancelled':
            comm = net = Decimal('0.00')
        else:
            comm = _q2(total * pct / HUNDRED)
            net = total - comm
        out.append((o, len(items), total, comm, net))
    return out


@vendor_api(['GET'])
def api_sales_export(request, profile):
    """GET /api/vendor/sales/export/?period=...&format=csv|pdf  -> file (app se share: WhatsApp / email).

    CSV: web export jaisi (+ payment, commission, net). PDF: summary + orders ki list (max 5000 orders).
    """
    r, bad = _sales_range(request)
    if bad:
        return bad
    vendor = profile.vendor
    pct = commission_percent(profile)
    fmt = (request.GET.get('format') or 'csv').strip().lower()
    rows = _export_rows(vendor, r, pct)
    name = f"sales_{r['from']}_{r['to']}"

    if fmt == 'pdf':
        try:
            body = _sales_pdf(profile, r, pct, rows)
        except Exception:
            logger.exception('Shopkeeper sales pdf error')
            return _err('Could not generate the PDF, try CSV.', 500, code='server')
        resp = HttpResponse(body, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="{name}.pdf"'
        return resp

    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{name}.csv"'
    resp.write('\ufeff')            # Excel mein UTF-8 theek khule
    w = csv.writer(resp)
    w.writerow(['Order No', 'Date', 'Customer', 'Status', 'Payment', 'Items', 'Total (Rs.)',
                'Commission (Rs.)', 'Net (Rs.)'])
    for o, n, total, comm, net in rows:
        w.writerow([_csv_safe(o.order_no), timezone.localtime(o.order_date).strftime('%Y-%m-%d %H:%M'),
                    _csv_safe(o.customer.name), o.get_status_display(),
                    'COD' if _pay_group(o.payment_method) == 'cod' else 'Online', n,
                    f'{total:.2f}', f'{comm:.2f}', f'{net:.2f}'])
    for s in vendor_counter.period_sales(vendor, r['start'], r['end']).prefetch_related('items')[:SALES_EXPORT_MAX_ROWS]:
        w.writerow([f'C-{s.sale_no}', timezone.localtime(s.created_at).strftime('%Y-%m-%d %H:%M'),
                    _csv_safe(s.customer.name if s.customer else 'Walk-in'), 'Counter', s.get_payment_method_display(),
                    len(s.items.all()), f'{s.total:.2f}', '0.00', f'{s.total:.2f}'])
    for x in vendor_counter.period_returns(vendor, r['start'], r['end'])[:SALES_EXPORT_MAX_ROWS]:
        w.writerow([f'SR-{x.return_no}', timezone.localtime(x.created_at).strftime('%Y-%m-%d %H:%M'),
                    _csv_safe(x.sale.customer.name if x.sale.customer else 'Walk-in'), 'Counter return',
                    x.method.title(), len(x.items), f'{-x.total:.2f}', '0.00', f'{-x.total:.2f}'])
    return resp


def _sales_pdf(profile, r, pct, rows):
    """Chhota PDF (reportlab, requirements mein pehle se). Sirf English/ASCII text (default font)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    def safe(t):
        return (str(t or '').encode('latin-1', 'replace').decode('latin-1')
                .replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))

    live = [x for x in rows if x[0].status != 'cancelled']
    sales = sum((x[2] for x in live), Decimal('0'))
    comm = sum((x[3] for x in live), Decimal('0'))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    st = getSampleStyleSheet()
    els = [Paragraph(safe(f'Sales Report - {profile.business_name or "Store"}'), st['Title']),
           Paragraph(f"{r['from']}  to  {r['to']}", st['Normal']), Spacer(1, 10)]
    summary = [['Orders (live)', str(len(live))], ['Sales (Rs.)', f'{sales:,.2f}'],
               [f'Commission {pct}% (Rs.)', f'{comm:,.2f}'], ['Net earning (Rs.)', f'{sales - comm:,.2f}']]
    t = Table(summary, colWidths=[200, 120])
    t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.grey), ('ALIGN', (1, 0), (1, -1), 'RIGHT')]))
    els += [t, Spacer(1, 14)]
    data = [['Order', 'Date', 'Customer', 'Status', 'Pay', 'Total', 'Net']]
    for o, n, total, c, net in rows:
        data.append([safe(o.order_no), timezone.localtime(o.order_date).strftime('%d-%m-%y %H:%M'),
                     safe((o.customer.name or '')[:18]), safe(o.get_status_display()),
                     'COD' if _pay_group(o.payment_method) == 'cod' else 'Online', f'{total:,.0f}', f'{net:,.0f}'])
    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0F766E')),
                           ('TEXTCOLOR', (0, 0), (-1, 0), colors.white), ('FONTSIZE', (0, 0), (-1, -1), 8),
                           ('GRID', (0, 0), (-1, -1), 0.3, colors.lightgrey),
                           ('ALIGN', (5, 0), (-1, -1), 'RIGHT')]))
    els.append(t)
    counter = list(vendor_counter.period_sales(profile.vendor, r['start'], r['end'])[:SALES_EXPORT_MAX_ROWS])
    back = list(vendor_counter.period_returns(profile.vendor, r['start'], r['end'])[:SALES_EXPORT_MAX_ROWS])
    if counter or back:
        rows_c = [['Counter sale', 'Date', 'Customer', 'Pay', 'Total']]
        for s in counter:
            rows_c.append([f'C-{s.sale_no}', timezone.localtime(s.created_at).strftime('%d-%m-%y %H:%M'),
                           safe((s.customer.name if s.customer else 'Walk-in')[:18]),
                           s.get_payment_method_display(), f'{s.total:,.0f}'])
        for x in back:
            rows_c.append([f'SR-{x.return_no}', timezone.localtime(x.created_at).strftime('%d-%m-%y %H:%M'),
                           safe((x.sale.customer.name if x.sale.customer else 'Walk-in')[:18]), 'Return',
                           f'{-x.total:,.0f}'])
        rows_c.append(['Total (no commission)', '', '', '',
                       f"{sum(s.total for s in counter) - sum(x.total for x in back):,.0f}"])
        t2 = Table(rows_c, repeatRows=1)
        t2.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.3, colors.lightgrey), ('FONTSIZE', (0, 0), (-1, -1), 8),
                                ('ALIGN', (4, 0), (4, -1), 'RIGHT')]))
        els += [Spacer(1, 14), t2]
    doc.build(els)
    return buf.getvalue()
