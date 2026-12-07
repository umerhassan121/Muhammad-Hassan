"""Wholesale Step 8: staff ke liye overdue invoices report, WhatsApp reminders aur customer statement (print/PDF)."""
from datetime import date

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from ...models import CompanyInfo, Customer
from ...security.permissions import perm_required
from ...utils.customer_statement import build_statement
from ...utils.overdue import group_by_customer, overdue_invoices
from ...utils.whatsapp_utils import WhatsAppBulkSender


def _overdue_parse_date(raw):
    """'YYYY-MM-DD' -> date, warna None (ghalat / khali tareekh ko chupke se nazar-andaz)."""
    try:
        return date.fromisoformat((raw or '').strip())
    except ValueError:
        return None


@login_required
@perm_required('view_reports', 'view_customers')
def overdue_invoices_report(request):
    """Overdue invoices: customer, bill no, baqi raqam, kitne din late, aur customer-wise total."""
    customer_id = request.GET.get('customer') or ''
    customer_ids = [int(customer_id)] if customer_id.isdigit() else None
    rows = overdue_invoices(customer_ids=customer_ids)
    groups = group_by_customer(rows)
    reminders = WhatsAppBulkSender.generate_overdue_links(customer_ids=customer_ids)
    links = {r['customer'].pk: r['url'] for r in reminders['links']}
    for g in groups:
        g['wa_url'] = links.get(g['customer'].pk)
    return render(request, 'orders/overdue_report.html', {
        'groups': groups,
        'grand_total': sum((g['total'] for g in groups), 0),
        'invoice_count': len(rows),
        'customers': Customer.objects.filter(customer_type='wholesale').order_by('name'),
        'selected_customer': customer_id,
    })


@login_required
@perm_required('view_reports', 'view_customers')
def customer_statement_print(request, pk):
    """Staff: customer ka khata, kisi bhi tareekh ke darmiyan, A4 print / PDF page."""
    customer = get_object_or_404(Customer, pk=pk)
    date_from, date_to = _overdue_parse_date(request.GET.get('from')), _overdue_parse_date(request.GET.get('to'))
    return render(request, 'orders/customer_statement_print.html', {
        'company': CompanyInfo.objects.first(), 'customer': customer,
        'st': build_statement(customer, date_from, date_to),
        'back_url': request.META.get('HTTP_REFERER') or '',
        'is_portal': False,
    })
