from datetime import datetime, date
from pathlib import Path
from typing import List, Dict, Any
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from src.database.connection import get_db
from src.database.models import SystemSetting


def _get_studio_info():
    with get_db() as db:
        def get_val(k, default=""):
            row = db.query(SystemSetting).filter_by(key=k).first()
            return row.value if row else default

        return {
            "name": get_val("studio_name", "Tatoolog Studio"),
            "cnpj": get_val("studio_cnpj", "00.000.000/0001-00"),
            "phone": get_val("studio_phone", "(11) 99999-8888"),
            "address": get_val("studio_address", "Rua das Artes, 100 - Centro"),
            "email": get_val("studio_email", "contato@tatoolog.com.br")
        }


def generate_pdf_report(
    output_path: str,
    title: str,
    subtitle: str,
    headers: List[str],
    data: List[List[Any]],
    summary_cards: List[Dict[str, str]] = None,
    col_widths: List[float] = None
) -> str:
    """Generate professional PDF report with studio branding and formatted tables."""
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm
    )

    studio = _get_studio_info()
    styles = getSampleStyleSheet()

    # Custom styles
    style_header_title = ParagraphStyle(
        'StudioTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=16,
        leading=18,
        textColor=colors.HexColor('#1e1b4b')
    )
    style_header_sub = ParagraphStyle(
        'StudioSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12,
        textColor=colors.HexColor('#6b7280')
    )
    style_doc_title = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=16,
        textColor=colors.HexColor('#4338ca'),
        spaceAfter=4
    )
    style_doc_sub = ParagraphStyle(
        'DocSub',
        parent=styles['Normal'],
        fontName='Helvetica-Oblique',
        fontSize=9,
        leading=12,
        textColor=colors.HexColor('#4b5563'),
        spaceAfter=10
    )
    style_cell = ParagraphStyle(
        'CellText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=10,
        textColor=colors.HexColor('#1f2937')
    )
    style_cell_header = ParagraphStyle(
        'CellHeaderText',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9,
        leading=11,
        textColor=colors.white
    )

    story = []

    # 1. Header Banner
    header_data = [
        [
            Paragraph(f"<b>{studio['name'].upper()}</b>", style_header_title),
            Paragraph(f"Emitido em: {datetime.now().strftime('%d/%m/%Y %H:%M')}", style_header_sub)
        ],
        [
            Paragraph(f"CNPJ: {studio['cnpj']} • Tel: {studio['phone']} • {studio['address']}", style_header_sub),
            Paragraph(f"Sistema Tatoolog v1.0", style_header_sub)
        ]
    ]
    t_header = Table(header_data, colWidths=[12 * cm, 5.5 * cm])
    t_header.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
    ]))
    story.append(t_header)
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#8b5cf6'), spaceAfter=12))

    # 2. Report Title & Subtitle
    story.append(Paragraph(title, style_doc_title))
    if subtitle:
        story.append(Paragraph(subtitle, style_doc_sub))

    # 3. Summary KPI Cards if present
    if summary_cards:
        cards_row = []
        for card in summary_cards:
            text = f"<b>{card.get('label', '').upper()}</b><br/><font size='12' color='#4338ca'><b>{card.get('value', '')}</b></font>"
            cards_row.append(Paragraph(text, style_cell))
        
        card_w = 17.5 * cm / max(len(summary_cards), 1)
        t_cards = Table([cards_row], colWidths=[card_w] * len(summary_cards))
        t_cards.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f3f4f6')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#d1d5db')),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(t_cards)
        story.append(Spacer(1, 14))

    # 4. Main Data Table
    table_rows = []
    # Header row
    table_rows.append([Paragraph(h, style_cell_header) for h in headers])

    # Content rows
    for row in data:
        formatted_row = []
        for val in row:
            formatted_row.append(Paragraph(str(val), style_cell))
        table_rows.append(formatted_row)

    if not col_widths:
        w_per_col = (17.5 * cm) / max(len(headers), 1)
        col_widths = [w_per_col] * len(headers)

    t_data = Table(table_rows, colWidths=col_widths, repeatRows=1)
    t_data.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f9fafb')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(t_data)

    # 5. Build Document
    doc.build(story)
    return output_path

