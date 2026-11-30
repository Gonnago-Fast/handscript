"""Turn a handwriting profile into an installable TrueType font (.ttf)."""
from __future__ import annotations

import re

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker

from .profile import Profile
from .render import _smooth_path

UPEM = 1000
K = 700.0          # font units per handwriting unit (capital height = 700)


def _rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = (dx * dx + dy * dy) ** 0.5 or 1e-9
    dmax, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        x, y = pts[i]
        d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / norm
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        return _rdp(pts[: idx + 1], eps)[:-1] + _rdp(pts[idx:], eps)
    return [pts[0], pts[-1]]


def _rdp_closed(pts, eps):
    """Simplify a closed polygon: split at the point farthest from the start."""
    if len(pts) < 4:
        return pts
    x0, y0 = pts[0]
    far = max(range(len(pts)), key=lambda i: (pts[i][0] - x0) ** 2 + (pts[i][1] - y0) ** 2)
    a = _rdp(pts[: far + 1], eps)
    b = _rdp(pts[far:] + [pts[0]], eps)
    return a[:-1] + b[:-1]


def _area(poly):
    a = 0.0
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        a += x1 * y2 - x2 * y1
    return a / 2


def size_factor(profile: Profile, cache) -> float:
    """Fonts need a normal size: if someone wrote small (or big) in the boxes, scale the
    glyphs so small letters reach the x-height and capitals the cap height."""
    import statistics
    ratios = []
    for chars, target in (("acemnorsuvwxz", 0.55), ("ABCDEFHIKLMNOPRSTUVWXZ", 1.0)):
        for ch in chars:
            smp = (profile.glyphs.get(ch) or [None])[0]
            if not smp:
                continue
            ys = [p[1] + cache.baseline_shift(ch, 0) for st in smp for p in st]
            if ys and -min(ys) > 0.05:
                ratios.append(-min(ys) / target)
    if len(ratios) < 3:
        return 1.0
    return max(0.5, min(2.5, 1.0 / statistics.median(ratios)))


def glyph_outline(strokes, width: float) -> QPainterPath:
    st = QPainterPathStroker()
    st.setWidth(width)
    st.setCapStyle(Qt.RoundCap)
    st.setJoinStyle(Qt.RoundJoin)
    out = QPainterPath()
    out.setFillRule(Qt.WindingFill)
    for s in strokes:
        if not s:
            continue
        if len(s) == 1:
            out.addEllipse(QPointF(s[0][0], s[0][1]), width * 0.6, width * 0.6)
        else:
            out.addPath(st.createStroke(_smooth_path(s)))
    return out.simplified()  # union of all overlapping pieces


def build_font(profile: Profile, path: str, pen_width=0.085, letter_spacing=0.08, word_spacing=0.42,
               family: str | None = None, align: bool = True):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.pens.recordingPen import RecordingPen  # noqa: F401  (ensures pens available)
    from fontTools.ttLib.tables._g_l_y_f import Glyph

    from .render import GlyphCache
    cache = GlyphCache(profile)
    chars = sorted(c for c in profile.glyphs if len(c) == 1 and profile.glyphs[c])
    scale = size_factor(profile, cache) if align else 1.0
    order = [".notdef", "space"]
    cmap = {32: "space", 0xA0: "space"}
    glyphs = {".notdef": Glyph(), "space": Glyph()}
    metrics = {".notdef": (int(0.5 * K), 0), "space": (int(word_spacing * K), 0)}

    for i, ch in enumerate(chars):
        name = f"uni{ord(ch):04X}"
        sample = profile.glyphs[ch][0]
        if align:  # sit on the baseline like in the app, at a normal font size
            dy = cache.baseline_shift(ch, 0)
            sample = [[[p[0] * scale, (p[1] + dy) * scale] + list(p[2:]) for p in st] for st in sample]
        outline = glyph_outline(sample, pen_width)
        polys = [[(p.x(), p.y()) for p in poly] for poly in outline.toSubpathPolygons()]
        polys = [p[:-1] if len(p) > 1 and p[0] == p[-1] else p for p in polys]
        polys = [p for p in polys if len(p) >= 3]
        br = outline.boundingRect()
        x0 = br.left()
        lsb_pad = 0.03
        pen = TTGlyphPen(None)
        from PySide6.QtGui import QPolygonF
        qpolys = [QPolygonF([QPointF(x, y) for x, y in p]) for p in polys]
        for j, poly in enumerate(polys):
            # nesting depth decides whether this is an outer contour or a hole
            depth = sum(1 for k2, q in enumerate(qpolys)
                        if k2 != j and q.containsPoint(QPointF(*poly[0]), Qt.OddEvenFill))
            pts = [(round((x - x0 + lsb_pad) * K), round(-y * K)) for x, y in poly]
            pts = _rdp_closed(pts, 2.0)
            dedup = []
            for p in pts:
                if not dedup or dedup[-1] != p:
                    dedup.append(p)
            pts = dedup
            if len(pts) < 3 or abs(_area(pts)) < 1:
                continue
            clockwise = _area(pts) < 0           # y-up coordinates
            want_cw = depth % 2 == 0             # TrueType: outer = clockwise
            if clockwise != want_cw:
                pts.reverse()
            pen.moveTo(pts[0])
            for p in pts[1:]:
                pen.lineTo(p)
            pen.closePath()
        g = pen.glyph()
        order.append(name)
        glyphs[name] = g
        cmap[ord(ch)] = name
        adv = round((br.width() + 2 * lsb_pad + letter_spacing) * K)
        metrics[name] = (max(adv, 50), round(lsb_pad * K))

    family = family or ("HandScript " + (re.sub(r"[^A-Za-z0-9 ]+", "", profile.name).strip() or "Handwriting"))
    ps = re.sub(r"[^A-Za-z0-9]", "", family) + "-Regular"
    fb = FontBuilder(UPEM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    glyf = fb.font["glyf"]
    hmtx = {}
    for n in order:
        g = glyf[n]
        g.recalcBounds(glyf)
        lsb = getattr(g, "xMin", 0) if g.numberOfContours else 0
        hmtx[n] = (metrics[n][0], lsb)
    fb.setupHorizontalMetrics(hmtx)
    asc, desc = round(1.35 * K), -round(0.65 * K)
    fb.setupHorizontalHeader(ascent=asc, descent=desc)
    fb.setupNameTable({"familyName": family, "styleName": "Regular",
                       "uniqueFontIdentifier": ps, "fullName": family, "psName": ps,
                       "version": "Version 1.0", "manufacturer": "HandScript"})
    fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, sTypoLineGap=round(0.3 * K),
                usWinAscent=asc, usWinDescent=-desc, sxHeight=round(0.55 * K),
                sCapHeight=round(K), achVendID="HSCR", fsType=0)
    fb.setupPost()
    fb.setupHead(unitsPerEm=UPEM)
    fb.font["head"].unitsPerEm = UPEM
    fb.save(path)
    return family
