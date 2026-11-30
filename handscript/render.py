"""Lays out text in the user's handwriting and paints it with a QPainter (units: points)."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen

from .profile import Profile, Settings

PAGE_SIZES_PT = {"A4": (595.28, 841.89), "Letter": (612.0, 792.0)}
MM = 72.0 / 25.4


@dataclass
class Placed:
    ch: str
    sample: int          # index into profile.glyphs[ch]; -1 = fallback font
    x: float             # pt, left edge of glyph
    y: float             # pt, baseline
    scale: float
    rot: float           # degrees
    dy: float            # units


class GlyphCache:
    """Pre-computes smoothed paths and bounds for every sample of a profile."""

    def __init__(self, profile: Profile):
        self.profile = profile
        self._cache = {}
        self._fallback = {}
        f = QFont("Segoe Print")
        f.setStyleHint(QFont.Cursive)
        f.setPointSizeF(100)
        self._font = f
        self._cap = QFontMetricsF(f).capHeight() or 70.0

    def sample(self, ch: str, idx: int):
        key = (ch, idx)
        if key not in self._cache:
            strokes = self.profile.glyphs[ch][idx]
            xs = [p[0] for s in strokes for p in s] or [0.0]
            self._cache[key] = (strokes, min(xs), max(xs))
        return self._cache[key]

    def fallback(self, ch: str):
        if ch not in self._fallback:
            path = QPainterPath()
            path.addText(0, 0, self._font, ch)
            k = 1.0 / self._cap
            from PySide6.QtGui import QTransform
            path = QTransform.fromScale(k, k).map(path)
            br = path.boundingRect()
            adv = QFontMetricsF(self._font).horizontalAdvance(ch) * k
            self._fallback[ch] = (path, br.left() if not br.isEmpty() else 0.0,
                                  (br.right() if not br.isEmpty() else adv))
        return self._fallback[ch]

    def width(self, ch: str, idx: int, st: Settings) -> float:
        """Advance width in units."""
        if idx < 0:
            _, x0, x1 = self.fallback(ch)
        else:
            _, x0, x1 = self.sample(ch, idx)
        return (x1 - x0) + st.pen_width + st.letter_spacing


class Layout:
    def __init__(self, pages, page_w, page_h):
        self.pages = pages
        self.page_w = page_w
        self.page_h = page_h


def layout_text(text: str, cache: GlyphCache, st: Settings) -> Layout:
    pw, ph = PAGE_SIZES_PT.get(st.page_size, PAGE_SIZES_PT["A4"])
    s = st.size_pt
    m = st.margin_mm * MM
    left, right = m, pw - m
    line_h = st.line_spacing * s
    top_base = m + s * 1.3
    bottom = ph - m
    rng = random.Random(st.seed)
    var = max(0.0, min(1.5, st.variation))
    glyphs = cache.profile.glyphs

    pages = [[]]
    state = {"x": left, "y": top_base, "drift": 0.0}

    def newline():
        state["x"] = left
        state["y"] += line_h
        state["drift"] = 0.0
        if state["y"] > bottom:
            pages.append([])
            state["y"] = top_base

    def choose(ch):
        n = len(glyphs.get(ch) or [])
        return rng.randrange(n) if n else -1

    def place_word(word):
        # choose samples first so we can measure the word
        picks = [(c, choose(c)) for c in word]
        w = sum(cache.width(c, i, st) for c, i in picks) * s
        if state["x"] > left and state["x"] + w > right:
            newline()
        for c, i in picks:
            cw = cache.width(c, i, st) * s
            if state["x"] + cw > right and state["x"] > left:
                newline()  # word longer than a whole line: break it
            state["drift"] += rng.gauss(0, 0.004 * var)
            state["drift"] = max(-0.05, min(0.05, state["drift"]))
            pages[-1].append(Placed(
                c, i, state["x"], state["y"],
                1.0 + rng.gauss(0, 0.035 * var),
                rng.gauss(0, 1.8 * var),
                state["drift"] + rng.gauss(0, 0.02 * var),
            ))
            state["x"] += cw * (1.0 + rng.gauss(0, 0.04 * var))

    text = text.replace("\r\n", "\n").replace("\t", "    ")
    for pi, para in enumerate(text.split("\n")):
        if pi > 0:
            newline()
        for tok in _tokens(para):
            if tok.isspace():
                state["x"] += len(tok) * st.word_spacing * s * (1.0 + rng.gauss(0, 0.1 * var))
            else:
                place_word(tok)
    return Layout(pages, pw, ph)


def _tokens(line: str):
    out, cur, sp = [], "", None
    for c in line:
        is_sp = c == " "
        if sp is None or is_sp == sp:
            cur += c
        else:
            out.append(cur)
            cur = c
        sp = is_sp
    if cur:
        out.append(cur)
    return out


def paint_paper(p: QPainter, lay: Layout, st: Settings):
    pw, ph = lay.page_w, lay.page_h
    p.fillRect(QRectF(0, 0, pw, ph), QColor("white"))
    s = st.size_pt
    m = st.margin_mm * MM
    if st.paper == "lined":
        pen = QPen(QColor(150, 190, 230), 0.6)
        p.setPen(pen)
        y = m + s * 1.3
        while y <= ph - m * 0.5:
            p.drawLine(QPointF(0, y), QPointF(pw, y))
            y += st.line_spacing * s
        p.setPen(QPen(QColor(230, 120, 120), 0.8))
        p.drawLine(QPointF(m - 6, 0), QPointF(m - 6, ph))
    elif st.paper == "grid":
        p.setPen(QPen(QColor(200, 210, 225), 0.5))
        step = 5 * MM
        x = 0.0
        while x <= pw:
            p.drawLine(QPointF(x, 0), QPointF(x, ph))
            x += step
        y = 0.0
        while y <= ph:
            p.drawLine(QPointF(0, y), QPointF(pw, y))
            y += step


def _smooth_path(pts) -> QPainterPath:
    path = QPainterPath(QPointF(pts[0][0], pts[0][1]))
    for i in range(1, len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        path.quadTo(QPointF(a[0], a[1]), QPointF((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    path.lineTo(QPointF(pts[-1][0], pts[-1][1]))
    return path


def paint_strokes(p: QPainter, strokes, color: QColor, width: float, use_pressure: bool):
    """Paint strokes in the current painter coordinate system (units)."""
    for stroke in strokes:
        if not stroke:
            continue
        if len(stroke) == 1:
            x, y = stroke[0][0], stroke[0][1]
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(x, y), width * 0.6, width * 0.6)
            p.setBrush(Qt.NoBrush)
            continue
        pressures = [pt[2] if len(pt) > 2 else 0.5 for pt in stroke]
        varying = use_pressure and (max(pressures) - min(pressures) > 0.05)
        if not varying:
            pen = QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            p.drawPath(_smooth_path(stroke))
            continue
        # pressure-sensitive: draw mid-point to mid-point segments with their own width
        mids = [stroke[0]] + [[(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (pa + pb) / 2]
                              for a, b, pa, pb in zip(stroke, stroke[1:], pressures, pressures[1:])] + [stroke[-1]]
        for i in range(len(mids) - 1):
            ctrl = stroke[i] if 0 < i < len(stroke) else mids[i]
            pr = pressures[min(i, len(pressures) - 1)]
            pen = QPen(color, width * (0.45 + 1.1 * pr), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            seg = QPainterPath(QPointF(mids[i][0], mids[i][1]))
            seg.quadTo(QPointF(ctrl[0], ctrl[1]), QPointF(mids[i + 1][0], mids[i + 1][1]))
            p.drawPath(seg)


def paint_page(p: QPainter, lay: Layout, index: int, cache: GlyphCache, st: Settings, paper=True):
    p.setRenderHint(QPainter.Antialiasing, True)
    if paper:
        paint_paper(p, lay, st)
    color = QColor(st.ink)
    s = st.size_pt
    for g in lay.pages[index]:
        p.save()
        p.translate(g.x, g.y)
        p.rotate(g.rot)
        p.scale(s * g.scale, s * g.scale)
        p.translate(st.pen_width / 2, g.dy)
        if g.sample < 0:
            path, x0, _ = cache.fallback(g.ch)
            p.translate(-x0, 0)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawPath(path)
        else:
            strokes, x0, _ = cache.sample(g.ch, g.sample)
            p.translate(-x0, 0)
            paint_strokes(p, strokes, color, st.pen_width, st.use_pressure)
        p.restore()


def missing_chars(text: str, profile: Profile) -> str:
    seen = []
    for c in text:
        if c in " \n\r\t" or profile.has(c) or c in seen:
            continue
        seen.append(c)
    return "".join(seen)
