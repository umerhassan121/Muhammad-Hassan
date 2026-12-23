"""Vendor portal: meri purchase, mera kharch aur profit report (sirf owner)."""
import csv
import uuid
from datetime import date, timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..models import Product, VendorExpense, VendorPurchase
from ..security.decorators import vendor_login_required
from . import vendor_books as books
from .vendor_profit import build_profit
from .vendor_statement import MAX_RANGE_DAYS
from .views_vendor_tools import _csv_safe
from .vendor_access import get_vendor_profile


def _approved_profile(request):
    profile = get_vendor_profile(request.user)
    if not profile.is_approved:
        messages.warning(request, '⏳ Aap ka account abhi approve nahi hua.')
        return None
    return profile


@vendor_login_required
def vendor_purchases(request):
    profile = _approved_profile(request)
    if profile is None:
        return redirect('vendor_dashboard')
    if request.method == 'POST':
        p = request.POST
        try:
            row = books.add_purchase(profile, request.user, p.get('product'), p.get('supplier'), p.get('qty'),
                                     p.get('unit_cost'), p.get('purchase_date'), p.get('note'), p.get('request_key'))
            messages.success(request, f'✅ {row.product_name}: purchase likh di, stock barh gaya.')
            return redirect('vendor_purchases')
        except books.BooksError as exc:
            messages.error(request, f'❌ {exc}')
    rows = VendorPurchase.objects.filter(profile=profile).prefetch_related('returns')
    return render(request, 'customer_portal/vendor/purchases.html', {
        'page_title': 'Meri Purchase',
        'profile': profile,
        'products': Product.objects.filter(vendor=profile.vendor, approval_status='approved').order_by('name'),
        'suppliers': rows.values_list('supplier', flat=True).distinct().order_by('supplier'),
        'page': Paginator(rows, 50).get_page(request.GET.get('page')),
        'today': timezone.localdate().isoformat(),
        'request_key': uuid.uuid4().hex,
        'form': request.POST,
    })


@require_POST
@vendor_login_required
def vendor_purchase_cancel(request, pk):
    profile = _approved_profile(request)
    if profile is None:
        return redirect('vendor_dashboard')
    try:
        books.cancel_purchase(profile, pk)
        messages.success(request, '✅ Purchase cancel ho gayi, stock wapas kam ho gaya.')
    except books.BooksError as exc:
        messages.error(request, f'❌ {exc}')
    return redirect('vendor_purchases')


@vendor_login_required
def vendor_expenses(request):
    profile = _approved_profile(request)
    if profile is None:
        return redirect('vendor_dashboard')
    if request.method == 'POST':
        p = request.POST
        try:
            books.add_expense(profile, request.user, p.get('category'), p.get('amount'), p.get('expense_date'),
                              p.get('note'), p.get('request_key'))
            messages.success(request, '✅ Kharch likh diya.')
            return redirect('vendor_expenses')
        except books.BooksError as exc:
            messages.error(request, f'❌ {exc}')
    rows = VendorExpense.objects.filter(profile=profile)
    today = timezone.localdate()
    month_total = rows.filter(cancelled_at__isnull=True, expense_date__gte=today.replace(day=1),
                              expense_date__lte=today).aggregate(t=Sum('amount'))['t'] or 0
    return render(request, 'customer_portal/vendor/expenses.html', {
        'page_title': 'Mera Kharch',
        'profile': profile,
        'categories': VendorExpense.CATEGORY_CHOICES,
        'month_total': month_total,
        'page': Paginator(rows, 50).get_page(request.GET.get('page')),
        'today': today.isoformat(),
        'request_key': uuid.uuid4().hex,
        'form': request.POST,
    })


@require_POST
@vendor_login_required
def vendor_expense_cancel(request, pk):
    profile = _approved_profile(request)
    if profile is None:
        return redirect('vendor_dashboard')
    try:
        books.cancel_expense(profile, pk)
        messages.success(request, '✅ Kharch cancel ho gaya.')
    except books.BooksError as exc:
        messages.error(request, f'❌ {exc}')
    return redirect('vendor_expenses')


def _period(request):
    """?from=&to= (default: is mahine). Ghalat ho to None."""
    today = timezone.localdate()
    try:
        start = date.fromisoformat(request.GET.get('from') or today.replace(day=1).isoformat())
        end = date.fromisoformat(request.GET.get('to') or today.isoformat())
    except ValueError:
        return None
    if start.year < 2000 or start > end or end > today or (end - start).days >= MAX_RANGE_DAYS:
        return None
    return start, end


@vendor_login_required
def vendor_profit(request):
    profile = _approved_profile(request)
    if profile is None:
        return redirect('vendor_dashboard')
    period = _period(request)
    today = timezone.localdate()
    if period is None:
        messages.error(request, '❌ Tareekh sahi nahi (zyada se zyada 1 saal, aaj tak).')
        return redirect('vendor_profit')
    return render(request, 'customer_portal/vendor/profit.html', {
        'page_title': 'Mera Profit', 'profile': profile, 'r': build_profit(profile, *period),
        'today': today.isoformat(), 'week_start': (today - timedelta(days=6)).isoformat(),
        'month_start': today.replace(day=1).isoformat(),
    })


@vendor_login_required
def vendor_profit_export(request):
    profile = _approved_profile(request)
    period = _period(request)
    if profile is None or period is None:
        return redirect('vendor_profit')
    r = build_profit(profile, *period)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="profit_{r["start"]}_{r["end"]}.csv"'
    response.write('\ufeff')
    out = csv.writer(response)
    out.writerow(['Item', 'Bika (qty)', 'Aap ka hissa', 'Average khareed', 'Khareed qeemat', 'Profit'])
    for row in r['rows']:
        unknown = row['cost'] is None
        out.writerow([_csv_safe(row['name']), row['units'], row['share'],
                      'maloom nahi' if unknown else row['avg_cost'], '' if unknown else row['cost'],
                      '' if unknown else row['profit']])
    out.writerow([])
    for label, value in [('Aap ka hissa (deals aur VAT ke baad)', r['share']),
                         ('Qeemat maloom na wali bikri (bahar)', -r['unknown_share']),
                         ('Bike hue maal ki khareed', -r['cogs']), ('Kharch', -r['expenses']),
                         ('Profit (adhoora)' if r['incomplete'] else 'Profit', r['profit']),
                         ('Sale wapsi (upar ke hisaab se ghata di gayi)', r['returns'])]:
        out.writerow([label, value])
    return response
