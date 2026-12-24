"""Vendor ke ek purchase bill ki detail aur PDF."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..models import VendorPurchase, VendorPurchaseBillPhoto, VendorSupplier
from .vendor_books import bill_totals


def get_bill(profile, bill_key):
    """Sirf isi vendor ka bill; na mile to None."""
    bill_key = (bill_key or '').strip()
    if not bill_key:
        return None
    rows = list(VendorPurchase.objects.filter(profile=profile, bill_key=bill_key)
                .prefetch_related('returns').order_by('id'))
    if not rows:
        return None
    first = rows[0]
    info = VendorSupplier.objects.filter(profile=profile, name__iexact=first.supplier).first()
    money = bill_totals(profile, [bill_key])[bill_key]
    return {
        'supplier': first.supplier, 'phone': info.phone if info else '', 'address': info.address if info else '',
        'bill_no': next((r.bill_no for r in rows if r.bill_no), ''), 'date': first.purchase_date.isoformat(),
        'note': first.note,
        'has_photo': VendorPurchaseBillPhoto.objects.filter(profile=profile, bill_key=bill_key).exists(), 'total': float(money['total']), 'paid': float(money['paid']),
        'items': [{'product': r.product_name, 'qty': float(r.qty), 'unit_cost': float(r.unit_cost),
                   'total': float(r.net_total), 'returned_qty': float(r.returned_qty),
                   'cancelled': r.cancelled_at is not None} for r in rows],
    }


def render_bill_pdf(bill):
    style = getSampleStyleSheet()

    def p(text, name='Normal'):
        return Paragraph(escape(str(text)), style[name])

    story = [p('Purchase bill', 'Title'), p(f"Supplier: {bill['supplier']}")]
    for label, key in (('Phone', 'phone'), ('Address', 'address'), ('Bill number', 'bill_no'), ('Note', 'note')):
        if bill[key]:
            story.append(p(f'{label}: {bill[key]}'))
    story += [p(f"Date: {bill['date']}"), Spacer(1, 12)]
    data = [['Product', 'Qty', 'Unit cost', 'Total']]
    for item in bill['items']:
        name = item['product'] + (' (cancelled)' if item['cancelled'] else '')
        if item['returned_qty']:
            back = f"{item['returned_qty']:.3f}".rstrip('0').rstrip('.')
            name += f' (returned {back})'
        qty = f"{item['qty']:.3f}".rstrip('0').rstrip('.')
        data.append([p(name), qty, f"{item['unit_cost']:,.2f}", f"{item['total']:,.2f}"])
    table = Table(data, colWidths=[250, 70, 90, 100], repeatRows=1)
    table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                               ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
                               ('ALIGN', (1, 0), (-1, -1), 'RIGHT'), ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    due = round(bill['total'] - bill['paid'], 2)
    story += [table, Spacer(1, 12), p(f"Total: Rs {bill['total']:,.2f}"), p(f"Paid: Rs {bill['paid']:,.2f}"),
              p(f"Due: Rs {due:,.2f}" if due >= 0 else f"Extra paid: Rs {-due:,.2f}")]
    out = BytesIO()
    SimpleDocTemplate(out, pagesize=A4).build(story)
    return out.getvalue()
