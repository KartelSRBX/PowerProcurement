"""The look shared by the PDFs the app sends out, the customer quote and the supplier order: A4, a title with
the number and dates, the two parties side by side, a table of items, sums, notes and a footer with pages."""

import io
from collections.abc import Sequence
from datetime import date
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONTS = Path(__file__).parent / "quotes" / "fonts"
ACCENT = colors.HexColor("#1f4e79")
GRID = colors.HexColor("#c9d1d9")
MUTED = colors.HexColor("#57606a")
WIDTH = A4[0] - 36 * mm

BASE = ParagraphStyle("base", fontName="PP", fontSize=9, leading=12.5)
SMALL = ParagraphStyle("small", parent=BASE, fontSize=8, leading=11, textColor=MUTED)
BOLD = ParagraphStyle("bold", parent=BASE, fontName="PP-Bold")
RIGHT = ParagraphStyle("right", parent=BASE, alignment=TA_RIGHT)
RIGHT_BOLD = ParagraphStyle("right_bold", parent=RIGHT, fontName="PP-Bold")
HEAD = ParagraphStyle("head", parent=BASE, fontName="PP-Bold", fontSize=8, textColor=colors.white)
HEAD_RIGHT = ParagraphStyle("head_right", parent=HEAD, alignment=TA_RIGHT)
TITLE = ParagraphStyle("title", parent=BASE, fontName="PP-Bold", fontSize=20, leading=24, textColor=ACCENT)

Party = tuple[str, str, str]  # label, name, the lines under the name


@lru_cache
def _fonts() -> None:
    pdfmetrics.registerFont(TTFont("PP", FONTS / "DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("PP-Bold", FONTS / "DejaVuSans-Bold.ttf"))


def _p(text: object, style: ParagraphStyle = BASE) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def day(d: date, lang: str) -> str:
    return d.strftime("%d.%m.%Y.") if lang == "sr" else d.strftime("%d %b %Y")


class Sheet:
    def __init__(self) -> None:
        _fonts()
        self.story: list = []

    def head(self, title: str, facts: Sequence[tuple[str, str]], left: Party, right: Party) -> None:
        """The title with its facts (the first one, the number, in bold), then the two parties."""
        rows = [[_p(k, SMALL), _p(v, RIGHT if n else RIGHT_BOLD)] for n, (k, v) in enumerate(facts)]
        box = Table(
            rows,
            colWidths=[24 * mm, 46 * mm],
            style=[("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)],
        )
        cells = [[_p(name, BOLD)] + ([_p(under)] if under else []) for _, name, under in (left, right)]
        self.story += [
            Table(
                [[_p(title, TITLE), box]],
                colWidths=[WIDTH - 70 * mm, 70 * mm],
                style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0)],
            ),
            Spacer(1, 6 * mm),
            Table(
                [[_p(left[0], SMALL), _p(right[0], SMALL)], cells],
                colWidths=[WIDTH / 2] * 2,
                style=[
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("LINEABOVE", (0, 0), (-1, 0), 0.8, ACCENT),
                ],
            ),
            Spacer(1, 7 * mm),
        ]

    def table(self, header: list[str], widths_mm: list[float], rows: list[list[str]], left: int) -> None:
        """One width may be 0: that column takes what is left. Columns from `left` on are right-aligned."""
        widths = [w * mm for w in widths_mm]
        widths[widths.index(0)] = WIDTH - sum(widths)
        cells = [[_p(h, HEAD if n < left else HEAD_RIGHT) for n, h in enumerate(header)]]
        cells += [[_p(c, BASE if n < left else RIGHT) for n, c in enumerate(row)] for row in rows]
        self.story.append(
            Table(
                cells,
                colWidths=widths,
                repeatRows=1,
                style=[
                    ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.4, GRID),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ],
            )
        )

    def sums(self, rows: list[tuple[str, str]]) -> None:
        """Label and amount; the last row is the total."""
        last = len(rows) - 1
        cells = [
            [_p(k, BOLD if n == last else BASE), _p(v, RIGHT_BOLD if n == last else RIGHT)]
            for n, (k, v) in enumerate(rows)
        ]
        box = Table(
            cells,
            colWidths=[46 * mm, 44 * mm],
            hAlign="RIGHT",
            style=TableStyle([("LINEABOVE", (0, -1), (-1, -1), 0.8, ACCENT)]),
        )
        self.story += [Spacer(1, 4 * mm), box]

    def notes(self, title: str, lines: list[str]) -> None:
        self.story += [Spacer(1, 8 * mm), _p(title, BOLD)] + [_p(x) for x in lines]

    def build(self, title: str, author: str, footer: str, page: str) -> bytes:
        def draw(canvas, doc):
            canvas.saveState()
            canvas.setFont("PP", 7.5)
            canvas.setFillColor(MUTED)
            canvas.drawString(18 * mm, 10 * mm, footer[:110])
            canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"{page} {doc.page}")
            canvas.restoreState()

        out = io.BytesIO()
        SimpleDocTemplate(
            out,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=20 * mm,
            title=title,
            author=author,
        ).build(self.story, onFirstPage=draw, onLaterPages=draw)
        return out.getvalue()
