"""Konstrutór PDF ho ReportLab (relatóriu stock, movimentu, finanseiru no nota servisu)."""
from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, A5, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import code128
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.platypus import HRFlowable, Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BLOOD = colors.HexColor('#8b0000')
MAROON = colors.HexColor('#5c0a14')
LIGHT = colors.HexColor('#f8ecec')
GRID = colors.HexColor('#d8b8b8')

styles = getSampleStyleSheet()
S_TITLE = ParagraphStyle('t', parent=styles['Title'], textColor=MAROON, fontSize=16, spaceAfter=2)
S_SUB = ParagraphStyle('s', parent=styles['Normal'], textColor=colors.grey, fontSize=9, alignment=1)
S_H = ParagraphStyle('h', parent=styles['Heading3'], textColor=BLOOD, spaceBefore=8, spaceAfter=4)
S_N = ParagraphStyle('n', parent=styles['Normal'], fontSize=9)
S_CELL = ParagraphStyle('c', parent=styles['Normal'], fontSize=8, leading=10)


def usd(v):
    return '$ {:,.2f}'.format(Decimal(v or 0))


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont('Helvetica', 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(doc.leftMargin, 1 * cm, '%s — %s' % (
        settings.SHOP_NAME, timezone.localtime().strftime('%d/%m/%Y %H:%M')))
    canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 1 * cm, 'Pájina %d' % doc.page)
    canvas.restoreState()


LOGO = str(settings.BASE_DIR / 'main' / 'static' / 'Image' / 'logo.png')


def _brand():
    """Kop: logo iha karuk, naran ofisina no kontaktu iha klaran."""
    text = [Paragraph(settings.SHOP_NAME.upper(), S_TITLE),
            Paragraph('%s · %s · %s' % (settings.SHOP_TAGLINE, settings.SHOP_ADDRESS, settings.SHOP_PHONE), S_SUB)]
    t = Table([[Image(LOGO, width=1.8 * cm, height=1.8 * cm), text]], colWidths=[2.2 * cm, None])
    t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('LEFTPADDING', (0, 0), (-1, -1), 0)]))
    return t


def _header(title, subtitle=''):
    out = [
        _brand(),
        Spacer(1, 6),
        HRFlowable(width='100%', thickness=2, color=BLOOD),
        Spacer(1, 8),
        Paragraph('<b>%s</b>' % title, ParagraphStyle('tt', parent=styles['Heading2'], textColor=MAROON, spaceAfter=2)),
    ]
    if subtitle:
        out.append(Paragraph(subtitle, S_N))
    out.append(Spacer(1, 8))
    return out


def _table(data, widths, align_right=(), total_row=False, font=8):
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [
        ('BACKGROUND', (0, 0), (-1, 0), MAROON),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), font),
        ('GRID', (0, 0), (-1, -1), 0.3, GRID),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, LIGHT]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]
    for c in align_right:
        st.append(('ALIGN', (c, 0), (c, -1), 'RIGHT'))
    if total_row:
        st += [('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
               ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecd0d0'))]
    t.setStyle(TableStyle(st))
    return t


def _render(story, pagesize=A4, margins=1.5 * cm):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=margins, rightMargin=margins,
                            topMargin=margins, bottomMargin=1.8 * cm, title=settings.SHOP_NAME)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def stock_report(parts):
    from inventory import replenishment
    infos = replenishment.analyse()
    rows = [['Nu', 'SKU', 'Naran pesa', 'Kategoria', 'Supplier', 'Stock', 'Min/ROP', 'Folin sosa', 'Valór stock']]
    total = Decimal('0')
    low = 0
    for i, p in enumerate(parts, 1):
        rows.append([i, p.sku, Paragraph(p.name, S_CELL), str(p.category or '—'), Paragraph(str(p.supplier or '—'), S_CELL),
                     ('%s *' % p.stock) if infos[p.pk].needs_action else p.stock,
                     '%s/%s' % (infos[p.pk].minimum, infos[p.pk].rop),
                     usd(p.purchase_price), usd(p.stock_value)])
        total += p.stock_value
        low += infos[p.pk].needs_action
    rows.append(['', '', 'TOTÁL', '', '', '', '', '', usd(total)])
    story = _header('Relatóriu Stock Pesa-Rezerva',
                    'Data: %s · Pesa presiza aksaun (*): <b>%d</b>' % (timezone.localdate().strftime('%d/%m/%Y'), low))
    story.append(_table(rows, [0.8 * cm, 2 * cm, 4.8 * cm, 2 * cm, 2.2 * cm, 1.2 * cm, 1.2 * cm, 1.7 * cm, 2 * cm],
                        align_right=(5, 6, 7, 8), total_row=True, font=7))
    return _render(story)


def movement_report(qs, d1, d2, label):
    rows = [['Data', 'Pesa', 'Tipu', 'Kuant.', 'Nota']]
    t_in = t_out = 0
    for m in qs:
        rows.append([timezone.localtime(m.created_at).strftime('%d/%m/%Y %H:%M'), Paragraph(m.part.name, S_CELL),
                     'Tama (In)' if m.movement_type == 'in' else 'Sai (Out)', m.quantity,
                     Paragraph(m.note or '—', S_CELL)])
        if m.movement_type == 'in':
            t_in += m.quantity
        else:
            t_out += m.quantity
    story = _header('Relatóriu Stock Tama no Sai',
                    'Períodu: %s – %s · Tipu: %s' % (d1.strftime('%d/%m/%Y'), d2.strftime('%d/%m/%Y'), label))
    story.append(_table(rows, [3 * cm, 6.5 * cm, 2.2 * cm, 1.5 * cm, 5 * cm], align_right=(3,)))
    story += [Spacer(1, 8), Paragraph('Total unidade tama: <b>%d</b> · Total unidade sai: <b>%d</b>' % (t_in, t_out), S_N)]
    return _render(story)


def repair_report(repairs, d1, d2, sales=()):
    """Relatóriu reparasaun (finanseiru): reparasaun ho status Remata iha períodu."""
    rows = [['Nú. Reparasaun', 'Data', 'Kliente', 'Ekipamentu', 'Mekániku', 'Pesa', 'Servisu', 'Total']]
    t_parts = t_service = t_profit = Decimal('0')
    repairs = list(repairs)
    for r in repairs:
        rows.append([r.repair_number, timezone.localtime(r.created_at).strftime('%d/%m/%y'),
                     Paragraph(r.customer.name, S_CELL), Paragraph(r.equipment.name, S_CELL),
                     r.technician.display_name if r.technician else '—',
                     usd(r.parts_total), usd(r.service_cost), usd(r.total)])
        t_parts += r.parts_total
        t_service += r.service_cost
        t_profit += r.profit
    rows.append(['', '', '', '', 'TOTÁL', usd(t_parts), usd(t_service), usd(t_parts + t_service)])
    sales = list(sales)
    t_sales = sum((x.total for x in sales), Decimal('0'))
    t_sales_profit = sum((x.profit for x in sales), Decimal('0'))
    story = _header('Relatóriu Reparasaun (Finanseiru)',
                    'Períodu: %s – %s · Reparasaun ho status <b>Remata</b>: %d' % (
                        d1.strftime('%d/%m/%Y'), d2.strftime('%d/%m/%Y'), len(repairs)))
    story.append(_table(rows, [2.9 * cm, 1.6 * cm, 3 * cm, 3 * cm, 2.2 * cm, 1.8 * cm, 1.8 * cm, 1.9 * cm],
                        align_right=(5, 6, 7), total_row=True, font=7))
    story.append(Paragraph('Rezumu', S_H))
    summary = [
        ['Rendimentu pesa iha reparasaun (unit_price x kuantidade)', usd(t_parts)],
        ['Rendimentu ongkos servisu', usd(t_service)],
        ['Rendimentu reparasaun', usd(t_parts + t_service)],
        ['Rendimentu faan pesa (%d faan)' % len(sales), usd(t_sales)],
        ['Rendimentu total', usd(t_parts + t_service + t_sales)],
        ['Lukru estimadu reparasaun (ongkos servisu + folin faan - folin sosa pesa)', usd(t_profit)],
        ['Lukru faan pesa', usd(t_sales_profit)],
        ['Lukru estimadu total', usd(t_profit + t_sales_profit)],
    ]
    t = Table(summary, colWidths=[13 * cm, 4 * cm])
    t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.3, GRID), ('FONTSIZE', (0, 0), (-1, -1), 9),
                           ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                           ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecd0d0')),
                           ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold')]))
    story.append(t)
    return _render(story)


def repair_invoice(r):
    """Invoice/nota reparasaun (A5): kliente, ekipamentu, pesa uza, ongkos no total."""
    story = _header('Invoice Reparasaun %s' % r.repair_number)
    info = [
        ['Data', timezone.localtime(r.created_at).strftime('%d/%m/%Y'), 'Status', r.get_status_display()],
        ['Kliente', r.customer.name, 'Telefone', r.customer.phone or '—'],
        ['Ekipamentu', r.equipment.name, 'Plaka', r.equipment.plate or '—'],
        ['Mekániku', r.technician.display_name if r.technician else '—', 'Nu. Rangka', r.equipment.serial_number or '—'],
    ]
    t = Table(info, colWidths=[2 * cm, 4.5 * cm, 2 * cm, 3.5 * cm])
    t.setStyle(TableStyle([('FONTSIZE', (0, 0), (-1, -1), 8.5),
                           ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                           ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
                           ('BOTTOMPADDING', (0, 0), (-1, -1), 2), ('TOPPADDING', (0, 0), (-1, -1), 2)]))
    story.append(t)
    if r.diagnosis:
        story += [Spacer(1, 4), Paragraph('<b>Diagnóstiku:</b> %s' % r.diagnosis, S_N)]
    story.append(Spacer(1, 6))
    rows = [['Nu', 'Pesa', 'Kuant.', 'Folin', 'Subtotal']]
    for i, it in enumerate(r.parts.select_related('part'), 1):
        rows.append([i, Paragraph(it.part.name, S_CELL), it.quantity, usd(it.unit_price), usd(it.subtotal)])
    if len(rows) == 1:
        rows.append(['', 'La uza pesa', '', '', ''])
    story.append(_table(rows, [0.8 * cm, 6.2 * cm, 1.3 * cm, 2 * cm, 2.2 * cm], align_right=(2, 3, 4)))
    story.append(Spacer(1, 6))
    tot = [['Total pesa', usd(r.parts_total)], ['Ongkos servisu', usd(r.service_cost)], ['TOTÁL', usd(r.total)]]
    tt = Table(tot, colWidths=[4 * cm, 3 * cm], hAlign='RIGHT')
    tt.setStyle(TableStyle([('ALIGN', (1, 0), (1, -1), 'RIGHT'), ('FONTSIZE', (0, 0), (-1, -1), 9),
                            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                            ('LINEABOVE', (0, -1), (-1, -1), 0.8, MAROON)]))
    story += [tt, Spacer(1, 18), Paragraph('Obrigadu ba konfiansa ba ita-nia ofisina.', S_SUB)]
    return _render(story, pagesize=A5, margins=1.2 * cm)


def sale_invoice(f):
    """Invoice pagamentu faan pesa (A5): sasán, total, osan selu no osan fila (USD)."""
    story = _header('Invoice %s' % f.invoice_number)
    info = [
        ['Data', timezone.localtime(f.created_at).strftime('%d/%m/%Y %H:%M'), 'Status', f.get_status_display()],
        ['Kliente', f.customer.name if f.customer else 'Kliente jerál', 'Kasir', f.cashier.display_name],
    ]
    t = Table(info, colWidths=[2 * cm, 4.8 * cm, 2 * cm, 3.2 * cm])
    t.setStyle(TableStyle([('FONTSIZE', (0, 0), (-1, -1), 8.5),
                           ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                           ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
                           ('BOTTOMPADDING', (0, 0), (-1, -1), 2), ('TOPPADDING', (0, 0), (-1, -1), 2)]))
    story += [t, Spacer(1, 6)]
    rows = [['Nu', 'Sasán', 'Kuant.', 'Folin', 'Subtotal']]
    for i, it in enumerate(f.items.select_related('part'), 1):
        rows.append([i, Paragraph(it.part.name, S_CELL), it.quantity, usd(it.unit_price), usd(it.subtotal)])
    story.append(_table(rows, [0.8 * cm, 6.2 * cm, 1.3 * cm, 2 * cm, 2.2 * cm], align_right=(2, 3, 4)))
    story.append(Spacer(1, 6))
    tot = [['Subtotal', usd(f.subtotal)]]
    if f.discount:
        tot.append(['Diskaun', '- ' + usd(f.discount)])
    tot += [['TOTÁL', usd(f.total)], ['Osan selu (cash)', usd(f.paid)], ['Osan fila', usd(f.change)]]
    total_idx = 2 if f.discount else 1
    tt = Table(tot, colWidths=[4.5 * cm, 3.2 * cm], hAlign='RIGHT')
    tt.setStyle(TableStyle([('ALIGN', (1, 0), (1, -1), 'RIGHT'), ('FONTSIZE', (0, 0), (-1, -1), 9),
                            ('FONTNAME', (0, total_idx), (-1, total_idx), 'Helvetica-Bold'),
                            ('LINEABOVE', (0, total_idx), (-1, total_idx), 0.8, MAROON),
                            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold')]))
    story += [tt, Spacer(1, 14)]
    if f.status == 'void':
        story.append(Paragraph('<font color="#8b0000"><b>FAAN ANULA ONA</b></font>', S_SUB))
    story.append(Paragraph('Obrigadu ba ita-nia konfiansa.', S_SUB))
    return _render(story, pagesize=A5, margins=1.2 * cm)


def part_labels(parts, copies=1, kind='qr'):
    """Etiketa pesa (A4, 3 kolun): QR code ka Code128 husi SKU + naran + folin. Batang hitam pekat ba scanner."""
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    cols, rows_n = (3, 9) if kind == 'code128' else (3, 8)
    lw, lh = (W - 2 * cm) / cols, (H - 2 * cm) / rows_n
    items = [p for p in parts for _ in range(max(1, copies))]
    for i, p in enumerate(items):
        pos = i % (cols * rows_n)
        if i and pos == 0:
            c.showPage()
        x = 1 * cm + (pos % cols) * lw
        y = H - 1 * cm - (pos // cols + 1) * lh
        c.setStrokeColor(GRID)
        c.setLineWidth(0.3)
        c.rect(x + 2, y + 2, lw - 4, lh - 4)
        c.setFillColor(colors.black)
        if kind == 'code128':
            bc = code128.Code128(p.sku, barHeight=0.85 * cm, barWidth=0.35 * mm)
            scale = min(1.0, (lw - 14) / bc.width)
            c.saveState()
            c.translate(x + (lw - bc.width * scale) / 2, y + 0.55 * cm)
            c.scale(scale, 1)
            bc.drawOn(c, 0, 0)
            c.restoreState()
            c.setFont('Helvetica-Bold', 7.5)
            c.drawCentredString(x + lw / 2, y + 0.22 * cm, p.sku)
            text_y = y + lh - 0.42 * cm
        else:
            size = 2.1 * cm
            qr = QrCodeWidget(p.sku, barLevel='M')
            bx = qr.getBounds()
            d = Drawing(size, size, transform=[size / (bx[2] - bx[0]), 0, 0, size / (bx[3] - bx[1]), 0, 0])
            d.add(qr)
            renderPDF.draw(d, c, x + 6, y + (lh - size) / 2 - 0.1 * cm)
            c.setFont('Helvetica-Bold', 9)
            c.drawString(x + size + 12, y + lh / 2 + 0.15 * cm, p.sku)
            text_y = y + lh - 0.5 * cm
        c.setFont('Helvetica', 6.5)
        c.setFillColor(colors.black)
        c.drawString(x + (6 if kind == 'code128' else 2.1 * cm + 12), text_y if kind == 'code128' else y + lh / 2 - 0.2 * cm,
                     p.name[:30 if kind == 'code128' else 22])
        c.setFont('Helvetica-Bold', 8.5)
        c.setFillColor(BLOOD)
        c.drawString(x + (6 if kind == 'code128' else 2.1 * cm + 12), (y + lh - 0.85 * cm) if kind == 'code128' else y + lh / 2 - 0.65 * cm,
                     usd(p.selling_price))
    c.save()
    return buf.getvalue()


def margin_report(rows, total, d1, d2):
    """Relatóriu margin kategoria: margin lista vs alvu PDF, valór stock, faan realizadu."""
    def p(v):
        return '—' if v is None else '%.1f%%' % v
    data = [['Kategoria', 'Margin lista', 'Alvu', 'Pesa', 'Valór stock\n(sosa)', 'Valór stock\n(faan)', 'Pot. lukru', 'Rendimentu', 'Lukru real.', 'Margin real.']]
    for r in rows:
        data.append([Paragraph(r['name'], S_CELL), p(r['list_margin']), ('%s%%' % r['target']) if r['target'] is not None else '—',
                     r['parts'], usd(r['stock_cost']), usd(r['stock_sell']), usd(r['stock_profit']),
                     usd(r['revenue']), usd(r['profit']), p(r['real_margin'])])
    data.append(['TOTÁL', p(total['list_margin']), '', total['parts'], usd(total['stock_cost']), usd(total['stock_sell']),
                 usd(total['stock_profit']), usd(total['revenue']), usd(total['profit']), p(total['real_margin'])])
    story = _header('Relatóriu Margin Kategoria',
                    'Faan realizadu: %s – %s (reparasaun remata + faan pesa, molok diskaun). '
                    'Margin = lukru ÷ folin sosa.' % (d1.strftime('%d/%m/%Y'), d2.strftime('%d/%m/%Y')))
    story.append(_table(data, [3.3 * cm, 1.6 * cm, 1.2 * cm, 1.0 * cm, 1.9 * cm, 1.9 * cm, 1.8 * cm, 1.9 * cm, 1.8 * cm, 1.6 * cm],
                        align_right=(1, 2, 3, 4, 5, 6, 7, 8, 9), total_row=True, font=7))
    return _render(story)


def reorder_report(groups, grand_total, lead, cover):
    """Draf order pembelian (purchase order draft): pesa presiza order, fahe tuir supplier."""
    from inventory import replenishment
    story = _header('Draf Order Pesa-Rezerva',
                    'Data: %s · Lead time %s loron · Kobertura %s loron' % (timezone.localdate().strftime('%d/%m/%Y'), lead, cover))
    if not groups:
        story.append(Paragraph('Stock hotu seguru — la presiza order.', S_N))
    for g in groups:
        sup = g['supplier']
        story.append(Paragraph('%s%s' % (sup.name if sup else 'Supplier seidauk define',
                                         (' · %s' % sup.phone) if sup and getattr(sup, 'phone', '') else ''), S_H))
        rows = [['Nu', 'SKU', 'Naran pesa', 'ABC', 'Status', 'Stock', 'ROP', 'Order', 'Folin', 'Total']]
        for n, i in enumerate(g['rows'], 1):
            rows.append([n, i.part.sku, Paragraph(i.part.name, S_CELL), i.abc, replenishment.LABEL[i.status],
                         i.stock, i.rop, i.suggested_qty, usd(i.unit_cost), usd(i.order_cost)])
        rows.append(['', '', 'TOTÁL supplier', '', '', '', '', g['units'], '', usd(g['total'])])
        story.append(_table(rows, [0.8 * cm, 2.2 * cm, 4.6 * cm, 0.9 * cm, 2.3 * cm, 1.1 * cm, 1.1 * cm, 1.3 * cm, 1.6 * cm, 1.9 * cm],
                            align_right=(5, 6, 7, 8, 9), total_row=True, font=7))
    story.append(Paragraph('<br/><b>TOTÁL ORDER: %s</b>' % usd(grand_total), S_N))
    return _render(story)
