"""Exporters: PDF (vector), DOCX, PNG, SVG, TXT."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QMarginsF, QRectF, QSize, QSizeF
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QColor
from PySide6.QtSvg import QSvgGenerator

from .render import GlyphCache, Layout, paint_page


def _page_size(lay: Layout) -> QPageSize:
    return QPageSize(QSizeF(lay.page_w, lay.page_h), QPageSize.Point, "", QPageSize.ExactMatch)


def export_pdf(path: str, lay: Layout, cache: GlyphCache, st, paper=True, title=""):
    w = QPdfWriter(path)
    w.setTitle(title or os.path.splitext(os.path.basename(path))[0])
    w.setCreator("HandScript")
    w.setResolution(1200)
    w.setPageLayout(QPageLayout(_page_size(lay), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    p = QPainter(w)
    k = w.resolution() / 72.0
    for i in range(len(lay.pages)):
        if i:
            w.newPage()
        p.save()
        p.scale(k, k)
        paint_page(p, lay, i, cache, st, paper)
        p.restore()
    p.end()


def render_image(lay: Layout, i: int, cache: GlyphCache, st, dpi=300, paper=True) -> QImage:
    k = dpi / 72.0
    img = QImage(int(lay.page_w * k), int(lay.page_h * k), QImage.Format_ARGB32)
    img.setDotsPerMeterX(int(dpi / 0.0254))
    img.setDotsPerMeterY(int(dpi / 0.0254))
    img.fill(QColor(255, 255, 255, 255 if paper else 0))
    p = QPainter(img)
    p.scale(k, k)
    paint_page(p, lay, i, cache, st, paper)
    p.end()
    return img


def _numbered(path: str, i: int, n: int) -> str:
    if n == 1:
        return path
    base, ext = os.path.splitext(path)
    return f"{base}_{i + 1:0{len(str(n))}d}{ext}"


def export_png(path: str, lay: Layout, cache: GlyphCache, st, dpi=300, paper=True) -> list[str]:
    out = []
    n = len(lay.pages)
    for i in range(n):
        fp = _numbered(path, i, n)
        render_image(lay, i, cache, st, dpi, paper).save(fp, "PNG")
        out.append(fp)
    return out


def export_svg(path: str, lay: Layout, cache: GlyphCache, st, paper=True) -> list[str]:
    out = []
    n = len(lay.pages)
    for i in range(n):
        fp = _numbered(path, i, n)
        g = QSvgGenerator()
        g.setFileName(fp)
        g.setSize(QSize(round(lay.page_w), round(lay.page_h)))
        g.setViewBox(QRectF(0, 0, lay.page_w, lay.page_h))
        g.setResolution(72)
        g.setTitle("HandScript page")
        p = QPainter(g)
        paint_page(p, lay, i, cache, st, paper)
        p.end()
        out.append(fp)
    return out


def export_docx(path: str, lay: Layout, cache: GlyphCache, st, text: str, dpi=250, paper=True):
    """Each page becomes a full-page picture, so it looks exactly like the preview.
    The typed text is stored too (as hidden text) so the document stays searchable."""
    from docx import Document
    from docx.shared import Pt, Emu

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Pt(lay.page_w)
    sec.page_height = Pt(lay.page_h)
    for attr in ("left_margin", "right_margin", "top_margin", "bottom_margin",
                 "header_distance", "footer_distance"):
        setattr(sec, attr, Emu(0))
    normal = doc.styles["Normal"]
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.0
    normal.font.size = Pt(1)

    with tempfile.TemporaryDirectory() as td:
        para = None
        for i in range(len(lay.pages)):
            img = render_image(lay, i, cache, st, dpi, paper)
            fp = os.path.join(td, f"p{i}.png")
            img.save(fp, "PNG")
            para = doc.paragraphs[0] if i == 0 and doc.paragraphs else doc.add_paragraph()
            if i:
                para.paragraph_format.page_break_before = True
            # leave a hair of room so Word doesn't push the picture onto an extra page
            para.add_run().add_picture(fp, width=Pt(lay.page_w - 1.5), height=Pt(lay.page_h - 3))
        if text.strip() and para is not None:
            r = para.add_run(" " + text.replace("\n", " "))
            r.font.hidden = True
        doc.core_properties.title = os.path.splitext(os.path.basename(path))[0]
        doc.core_properties.author = "HandScript"
        doc.save(path)


def export_txt(path: str, text: str):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
