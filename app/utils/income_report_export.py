"""Income Sources report -> Excel (.xlsx) and PDF bytes.  No Django needed: it only reads the plain `data` dict that
the report view builds (see _report_data in views_frontend/finance/income_sources.py).

data = {'company', 'year', 'cur_label', 'prev_label',
        'months':  [{'label', 'income', 'expense', 'profit'}, ...12],
        'compare': [{'name', 'depth', 'cur_income', 'cur_expense', 'cur_profit', 'prev_income', 'prev_expense',
                     'prev_profit', 'change', 'pct'}, ...],
        'saving':  {'opening', 'closing', 'months': [{'label', 'jama', 'nikala', 'net', 'balance'}, ...],
                    'sources': [{'name', 'depth', 'balance', 'target', 'pct'}, ...]}}
PDF uses the built-in Helvetica font, so source names in Urdu script do not show in the PDF (Excel shows them fine).
"""
import io


def _f(x):
    return float(x) if x is not None else 0.0


def _month_rows(data):
    return [[m['label'], _f(m['income']), _f(m['expense']), _f(m['profit'])] for m in data['months']]


def _compare_rows(data):
    out = []
    for r in data['compare']:
        pct = '' if r['pct'] is None else round(_f(r['pct']), 1)
        out.append([('   ' * r['depth']) + r['name'], _f(r['cur_income']), _f(r['cur_expense']), _f(r['cur_profit']),
                    _f(r['prev_income']), _f(r['prev_expense']), _f(r['prev_profit']), _f(r['change']), pct])
    return out


def _saving_month_rows(data):
    return [[m['label'], _f(m['jama']), _f(m['nikala']), _f(m['net']), _f(m['balance'])] for m in data['saving']['months']]


def _saving_source_rows(data):
    return [[('   ' * r['depth']) + r['name'], _f(r['balance']), _f(r['target']) if r['target'] else '',
             '' if r['pct'] is None else r['pct']] for r in data['saving']['sources']]


MONTH_HEAD = ['Month', 'Income', 'Expense', 'Profit']
COMPARE_HEAD = ['Source', 'Income', 'Expense', 'Profit', 'Prev income', 'Prev expense', 'Prev profit',
                'Profit change', 'Change %']
SAVING_HEAD = ['Month', 'Jama', 'Nikala', 'Net', 'Balance']
SAVING_SRC_HEAD = ['Source', 'Saving balance', 'Target', 'Target %']


def build_xlsx(data):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    head_font, head_fill = Font(bold=True, color='FFFFFF'), PatternFill('solid', fgColor='4F46E5')

    def sheet(ws, title, head, rows, widths):
        ws.title = title
        ws.append([f"{data['company']} - {title} ({data['year']})"])
        ws['A1'].font = Font(bold=True, size=13)
        ws.append([])
        ws.append(head)
        for c in ws[3]:
            c.font, c.fill, c.alignment = head_font, head_fill, Alignment(horizontal='center')
        for r in rows:
            ws.append(r)
        for row in ws.iter_rows(min_row=4, min_col=2):
            for c in row:
                if isinstance(c.value, float):
                    c.number_format = '#,##0.00'
        for i, w in enumerate(widths):
            ws.column_dimensions[chr(65 + i)].width = w
        ws.freeze_panes = 'A4'

    sheet(wb.active, 'Monthly', MONTH_HEAD, _month_rows(data), [22, 16, 16, 16])
    sheet(wb.create_sheet(), f"{data['cur_label']} vs {data['prev_label']}"[:31], COMPARE_HEAD, _compare_rows(data),
          [34, 14, 14, 14, 14, 14, 14, 14, 11])
    ws = wb.create_sheet()
    sheet(ws, 'Saving', SAVING_HEAD, _saving_month_rows(data), [22, 16, 16, 16, 16])
    ws.append([])
    ws.append(['Opening balance', _f(data['saving']['opening'])])
    ws.append(['Closing balance', _f(data['saving']['closing'])])
    ws.append([])
    ws.append(SAVING_SRC_HEAD)
    for c in ws[ws.max_row]:
        c.font, c.fill = head_font, head_fill
    for r in _saving_source_rows(data):
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(data):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    def money(v):
        return f'{v:,.2f}' if isinstance(v, float) else str(v)

    def table(head, rows, widths=None):
        body = [head] + [[money(c) if i else str(c) for i, c in enumerate(r)] for r in rows]
        t = Table(body, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4F46E5')), ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'), ('GRID', (0, 0), (-1, -1), 0.25, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F3F4F6')]),
        ]))
        return t

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title='Income Sources report')
    st = getSampleStyleSheet()
    safe = lambda s: str(s).encode('latin-1', 'replace').decode('latin-1')      # Helvetica has no Urdu glyphs
    data = {**data, 'compare': [{**r, 'name': safe(r['name'])} for r in data['compare']],
            'saving': {**data['saving'], 'sources': [{**r, 'name': safe(r['name'])} for r in data['saving']['sources']]}}
    story = [Paragraph(safe(f"{data['company']} - Income Sources report {data['year']}"), st['Title']),
             Paragraph('Monthly income, expense and profit', st['Heading3']),
             table(MONTH_HEAD, _month_rows(data), [60 * mm, 40 * mm, 40 * mm, 40 * mm]), PageBreak(),
             Paragraph(f"{data['cur_label']} compared with {data['prev_label']}", st['Heading3']),
             table(COMPARE_HEAD, _compare_rows(data), [62 * mm] + [24 * mm] * 7 + [20 * mm]), PageBreak(),
             Paragraph('Saving (jama / nikala) by month', st['Heading3']),
             table(SAVING_HEAD, _saving_month_rows(data), [50 * mm] + [36 * mm] * 4), Spacer(1, 6 * mm),
             Paragraph(f"Opening balance: {data['saving']['opening']:,.2f} &nbsp;&nbsp; "
                       f"Closing balance: {data['saving']['closing']:,.2f}", st['Normal']), Spacer(1, 4 * mm),
             table(SAVING_SRC_HEAD, _saving_source_rows(data), [70 * mm, 40 * mm, 40 * mm, 30 * mm])]
    doc.build(story)
    return buf.getvalue()
