"""RPT-04: laporan PDF dari lembar yang sama dengan Excel."""
import io
from pathlib import Path
from xml.sax.saxutils import escape

from fastapi import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

FOLDER = Path("/usr/share/fonts/truetype/dejavu")
FONT, BOLD = "Helvetica", "Helvetica-Bold"
if (FOLDER / "DejaVuSans.ttf").exists():  # nama dengan huruf di luar Latin tetap terbaca
    pdfmetrics.registerFont(TTFont("DejaVu", FOLDER / "DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", FOLDER / "DejaVuSans-Bold.ttf"))
    FONT, BOLD = "DejaVu", "DejaVu-Bold"
CELL = ParagraphStyle("cell", fontName=FONT, fontSize=7, leading=9)
HEAD = ParagraphStyle("head", fontName=BOLD, fontSize=7, leading=9)
TITLE = ParagraphStyle("title", fontName=BOLD, fontSize=14, leading=18, spaceAfter=2 * mm)
SECTION = ParagraphStyle("section", fontName=BOLD, fontSize=10, leading=14, spaceBefore=4 * mm, spaceAfter=1.5 * mm)


def shown(value) -> str:
    if value is None:
        return "–"
    if isinstance(value, float):
        return f"{value:.1f}"
    if isinstance(value, int):
        return f"{value:,}".replace(",", ".")
    return str(value)


def widths(header: list[str], rows: list[list], room: float) -> list[float]:
    """Kolom selebar kata terpanjangnya dulu supaya kata tidak terpotong; sisa lebar dibagi menurut panjang isinya."""
    pad = 13  # jarak kiri dan kanan sel
    texts = [[shown(r[n]) for r in rows[:200]] for n in range(len(header))]
    least = [min(max([pdfmetrics.stringWidth(w, BOLD, 7) for w in h.split()] + [pdfmetrics.stringWidth(w, FONT, 7) for x in texts[n] for w in x.split()]
                     + [0]) + pad, room / 4) for n, h in enumerate(header)]
    if sum(least) >= room:
        return [room * n / sum(least) for n in least]
    longest = [min(max([len(h), *map(len, texts[n])]), 40) for n, h in enumerate(header)]
    return [least[n] + (room - sum(least)) * longest[n] / sum(longest) for n in range(len(header))]


def pdf(title: str, sheets: list[tuple[str, list[str], list[list]]], filename: str) -> Response:
    out = io.BytesIO()
    page = landscape(A4)
    room = page[0] - 24 * mm
    parts = [Paragraph(escape(title), TITLE)]
    for name, header, rows in sheets:
        parts.append(Paragraph(escape(name), SECTION))
        if not rows:
            parts.append(Paragraph("Tidak ada data pada periode ini.", CELL))
            continue
        cells = [[Paragraph(escape(h), HEAD) for h in header], *([Paragraph(escape(shown(v)), CELL) for v in row] for row in rows)]
        table = LongTable(cells, colWidths=widths(header, rows, room), repeatRows=1)
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d2dc")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        parts += [table, Spacer(1, 2 * mm)]

    def number(canvas, document):
        canvas.setFont(FONT, 7)
        canvas.drawRightString(page[0] - 12 * mm, 7 * mm, f"E-TALE  {document.page}")

    SimpleDocTemplate(out, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=13 * mm, title=title,
                      author="E-TALE").build(parts, onFirstPage=number, onLaterPages=number)
    return Response(out.getvalue(), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
