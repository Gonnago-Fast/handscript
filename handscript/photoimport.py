"""Handwriting from a photo: print a template, fill it in by hand, photograph or scan it.

The template has four black corner markers (to find and straighten the page in a
photo), a 20-bit code at the bottom (which page / language / character groups /
samples it is), and one box per character sample with the same guide lines as the
on-screen boxes. Ink in each box is turned back into pen strokes (skeletonised),
in the same coordinate system the app uses for drawn samples.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen

from . import charsets
from .profile import CAP, DESC, X_HEIGHT

# --- template geometry (millimetres, A4 portrait) ---------------------------------
PAGE_W, PAGE_H = 210.0, 297.0
MARK = 10.0                                     # corner marker size
MARK_TL = [(8, 8), (192, 8), (8, 279), (192, 279)]   # top-left corners of the markers
MARK_C = [(x + MARK / 2, y + MARK / 2) for x, y in MARK_TL]
COLS, ROWS = 6, 9
GRID_X, GRID_Y = 15.0, 34.0
CELL_W, CELL_H = 30.0, 26.6
LABEL_H = 4.6
BOX_W, BOX_H = 28.0, 20.0
TOP, BOTTOM = -1.35, 0.7                        # same units as the on-screen boxes
SPAN = BOTTOM - TOP
CODE_BITS = 20
CODE_X0, CODE_STEP, CODE_Y, CODE_SZ = 30.0, 7.5, 281.0, 4.0
PER_PAGE = COLS * ROWS
PX_PER_MM = 10.0
LANGS = list(charsets.LANGUAGES)
GROUP_KEYS = list(charsets.GROUPS)


def box_rect(i: int):
    """Writing box of cell i on its page, in mm."""
    r, c = divmod(i, COLS)
    x = GRID_X + c * CELL_W + (CELL_W - BOX_W) / 2
    y = GRID_Y + r * CELL_H + LABEL_H
    return x, y, BOX_W, BOX_H


# --- page code -----------------------------------------------------------------------
def encode(page: int, lang: str, groups, samples: int) -> list[int]:
    li = LANGS.index(lang) if lang in LANGS else 0
    gmask = sum(1 << GROUP_KEYS.index(g) for g in groups if g in GROUP_KEYS)
    v = 1 | (page << 1) | (li << 5) | (gmask << 10) | ((samples - 1) << 16)
    bits = [(v >> k) & 1 for k in range(CODE_BITS - 1)]
    return bits + [sum(bits) % 2]               # even parity


def decode(bits):
    if len(bits) != CODE_BITS or sum(bits[:-1]) % 2 != bits[-1] or not bits[0]:
        return None
    v = sum(b << k for k, b in enumerate(bits[:-1]))
    page, li, gmask, samples = (v >> 1) & 15, (v >> 5) & 31, (v >> 10) & 63, ((v >> 16) & 3) + 1
    if li >= len(LANGS):
        return None
    groups = [g for k, g in enumerate(GROUP_KEYS) if gmask >> k & 1]
    return page, LANGS[li], groups, samples


def cells_for(lang, groups, samples):
    """All (char, sample index) cells of a template, in order."""
    return [(c, s) for c in charsets.characters_for(lang, groups) for s in range(samples)]


def page_count(lang, groups, samples) -> int:
    return max(1, math.ceil(len(cells_for(lang, groups, samples)) / PER_PAGE))


# --- drawing the template ----------------------------------------------------------------
def _text(p: QPainter, rect, size_mm, text, flags, bold=False, color=QColor(40, 40, 40)):
    """Draw text with a size in mm (QFont only takes whole pixel sizes, so draw at 10x)."""
    p.save()
    p.scale(0.1, 0.1)
    f = QFont("Arial")
    f.setPixelSize(max(1, round(size_mm * 10)))
    f.setBold(bold)
    p.setFont(f)
    p.setPen(color)
    x, y, w, h = rect
    p.drawText(QRectF(x * 10, y * 10, w * 10, h * 10), flags, text)
    p.restore()


def draw_template_page(p: QPainter, page: int, lang: str, groups, samples: int):
    """Draw one template page. The painter must be scaled to millimetres."""
    p.setRenderHint(QPainter.Antialiasing)
    p.fillRect(QRectF(0, 0, PAGE_W, PAGE_H), QColor("white"))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("black"))
    for x, y in MARK_TL:
        p.drawRect(QRectF(x, y, MARK, MARK))
    for k, b in enumerate(encode(page, lang, groups, samples)):
        r = QRectF(CODE_X0 + k * CODE_STEP, CODE_Y, CODE_SZ, CODE_SZ)
        if b:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("black"))
        else:
            p.setPen(QPen(QColor(205, 205, 205), 0.2))
            p.setBrush(Qt.NoBrush)
        p.drawRect(r)

    n_pages = page_count(lang, groups, samples)
    _text(p, (22, 8, 166, 8), 5, f"HandScript template — page {page + 1} of {n_pages}",
          Qt.AlignLeft | Qt.AlignVCenter, bold=True)
    _text(p, (22, 18, 166, 15), 2.9, "Write each character once in its box with a dark pen, sitting on the solid blue line. "
               "Small letters reach the dotted line, capitals the top line, g j p q y hang below. "
               "Don't write over the black squares. Then photograph or scan all pages flat and "
               "import them (Handwriting → Import from photo).", Qt.AlignLeft | Qt.TextWordWrap)

    cells = cells_for(lang, groups, samples)[page * PER_PAGE:(page + 1) * PER_PAGE]
    k = BOX_H / SPAN
    for i, (ch, s) in enumerate(cells):
        x, y, w, h = box_rect(i)
        _text(p, (x, y - LABEL_H, w, LABEL_H - 0.4), 3.4,
              f"{ch}" + (f"  ({s + 1})" if samples > 1 else ""), Qt.AlignLeft | Qt.AlignBottom,
              color=QColor(110, 110, 110))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(200, 200, 200), 0.25))
        p.drawRect(QRectF(x, y, w, h))
        for u, col, style in ((CAP, QColor(185, 200, 235), Qt.DashLine),
                              (X_HEIGHT, QColor(185, 225, 195), Qt.DotLine),
                              (0.0, QColor(150, 190, 240), Qt.SolidLine),
                              (DESC, QColor(235, 200, 200), Qt.DashLine)):
            yy = y + (u - TOP) * k
            pen = QPen(col, 0.35 if style == Qt.SolidLine else 0.25, style)
            p.setPen(pen)
            p.drawLine(QPointF(x, yy), QPointF(x + w, yy))


def save_template_pdf(path: str, lang: str, groups, samples: int) -> int:
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter
    w = QPdfWriter(path)
    w.setResolution(600)
    w.setTitle("HandScript handwriting template")
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    p = QPainter(w)
    n = page_count(lang, groups, samples)
    k = w.resolution() / 25.4
    for page in range(n):
        if page:
            w.newPage()
        p.save()
        p.scale(k, k)
        draw_template_page(p, page, lang, groups, samples)
        p.restore()
    p.end()
    return n


# --- reading a photo -------------------------------------------------------------------------
class ImportError_(Exception):
    pass


def _load(path):
    import cv2
    import numpy as np
    data = np.fromfile(path, dtype=np.uint8)          # works with non-ASCII paths on Windows
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise ImportError_("This file isn't an image HandScript can read (use JPG or PNG).")
    return img


def _lightness_ratio(gray):
    """Divide by the blurred background so shadows and uneven light don't matter."""
    import cv2
    import numpy as np
    g = gray.astype(np.float32) + 1
    k = max(31, (min(gray.shape) // 12) | 1)
    bg = cv2.dilate(g, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))
    bg = cv2.GaussianBlur(bg, (k, k), 0)
    return np.clip(g / bg, 0, 1.2)


def find_markers(img):
    import cv2
    import numpy as np
    h, w = img.shape[:2]
    scale = 1600 / max(h, w) if max(h, w) > 1600 else 1.0
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale != 1 else img
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    cands = []
    area_img = small.shape[0] * small.shape[1]
    contours = []
    # try a few thresholds: Otsu for clean scans, fixed ones for photos with a dark background
    for t in (None, 70, 100):
        if t is None:
            _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        else:
            _, bw = cv2.threshold(gray, t, 255, cv2.THRESH_BINARY_INV)
        cs, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        contours += list(cs)
    seen = set()
    for c in contours:
        a = cv2.contourArea(c)
        if a < area_img * 0.0002 or a > area_img * 0.02:
            continue
        x, y, bw_, bh_ = cv2.boundingRect(c)
        hull = cv2.convexHull(c)
        solidity = a / max(cv2.contourArea(hull), 1)
        approx = cv2.approxPolyDP(hull, 0.08 * cv2.arcLength(hull, True), True)
        if len(approx) == 4 and solidity > 0.85 and 0.5 < bw_ / max(bh_, 1) < 2:
            m = cv2.moments(c)
            cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
            key = (round(cx / 4), round(cy / 4))
            if key not in seen:
                seen.add(key)
                cands.append((a, cx, cy))
    if len(cands) < 4:
        raise ImportError_("Couldn't find the four black corner squares. Make sure the whole page "
                           "is in the picture and well lit.")
    amax = max(c[0] for c in cands)
    cands = [c for c in cands if c[0] > amax * 0.3]
    sh, sw = small.shape[:2]
    corners = [(0, 0), (sw, 0), (0, sh), (sw, sh)]
    chosen = []
    for cx, cy in corners:
        best = min(cands, key=lambda c: (c[1] - cx) ** 2 + (c[2] - cy) ** 2)
        chosen.append((best[1] / scale, best[2] / scale))
    if len({(round(x), round(y)) for x, y in chosen}) < 4:
        raise ImportError_("Couldn't tell the four corner squares apart.")
    return chosen


def straighten(img, markers):
    import cv2
    import numpy as np
    src = np.float32(markers)
    dst = np.float32([(x * PX_PER_MM, y * PX_PER_MM) for x, y in MARK_C])
    M = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(img, M, (int(PAGE_W * PX_PER_MM), int(PAGE_H * PX_PER_MM)),
                               flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))


def read_code(ratio):
    bits = []
    for k in range(CODE_BITS):
        x = (CODE_X0 + k * CODE_STEP + CODE_SZ / 2) * PX_PER_MM
        y = (CODE_Y + CODE_SZ / 2) * PX_PER_MM
        r = int(CODE_SZ * PX_PER_MM * 0.25)
        patch = ratio[int(y) - r:int(y) + r, int(x) - r:int(x) + r]
        bits.append(1 if patch.mean() < 0.5 else 0)
    return decode(bits)


def _zhang_suen(img):
    import numpy as np
    sk = img.astype(np.uint8).copy()
    while True:
        changed = False
        for step in (0, 1):
            P = np.pad(sk, 1)
            p2, p3, p4 = P[:-2, 1:-1], P[:-2, 2:], P[1:-1, 2:]
            p5, p6, p7 = P[2:, 2:], P[2:, 1:-1], P[2:, :-2]
            p8, p9 = P[1:-1, :-2], P[:-2, :-2]
            nb = [p2, p3, p4, p5, p6, p7, p8, p9]
            B = sum(n.astype(np.int32) for n in nb)
            seq = nb + [p2]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.int32) for i in range(8))
            if step == 0:
                c1, c2 = p2 * p4 * p6, p4 * p6 * p8
            else:
                c1, c2 = p2 * p4 * p8, p2 * p6 * p8
            m = (sk == 1) & (B >= 2) & (B <= 6) & (A == 1) & (c1 == 0) & (c2 == 0)
            if m.any():
                sk[m] = 0
                changed = True
        if not changed:
            return sk


_NB = [(-1, 0), (0, 1), (1, 0), (0, -1), (-1, 1), (1, 1), (1, -1), (-1, -1)]  # 4-neighbours first


def _trace(sk):
    """Turn a 1-px skeleton into polylines (list of [(x, y), ...] in pixels)."""
    import numpy as np
    ys, xs = np.nonzero(sk)
    pix = set(zip(ys.tolist(), xs.tolist()))
    def nbrs(p):
        return [(p[0] + dy, p[1] + dx) for dy, dx in _NB if (p[0] + dy, p[1] + dx) in pix]
    visited = set()
    strokes = []
    while True:
        rest = pix - visited
        if not rest:
            break
        # start at an end point if there is one, so strokes aren't split in the middle
        start = min(rest, key=lambda p: (len([q for q in nbrs(p) if q not in visited]), p))
        line = []
        prev = [q for q in nbrs(start) if q in visited]
        branch = bool(prev)
        if prev:
            line.append(prev[0])               # connect to the stroke we branched from
        cur = start
        while cur is not None:
            visited.add(cur)
            line.append(cur)
            nxt = [q for q in nbrs(cur) if q not in visited]
            cur = nxt[0] if nxt else None
        strokes.append(([(x, y) for y, x in line], branch))
    return strokes


def _rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy)
    best, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        x, y = pts[i]
        d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / n if n else math.hypot(x - x1, y - y1)
        if d > best:
            best, idx = d, i
    if best > eps:
        return _rdp(pts[:idx + 1], eps)[:-1] + _rdp(pts[idx:], eps)
    return [pts[0], pts[-1]]


def extract_strokes(ratio_box, inset_px):
    """Ink inside one box → strokes in the app's unit coordinates (or None if empty)."""
    import cv2
    import numpy as np
    ink = (ratio_box < 0.62).astype(np.uint8)
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink, 8)
    keep = np.zeros_like(ink)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= 12:
            keep[lab == i] = 1
    if keep.sum() < 25:
        return None
    sk = _zhang_suen(keep)
    ppu = BOX_H * PX_PER_MM / SPAN
    strokes = []
    # thinning can erase a small round blob completely: keep it as a dot
    _, cents = None, cv2.connectedComponentsWithStats(keep, 8)
    n2, lab2, stats2, cent2 = cents
    for i in range(1, n2):
        if not sk[lab2 == i].any():
            x, y = cent2[i]
            strokes.append([[round((x + inset_px) / ppu, 4), round((y + inset_px) / ppu + TOP, 4), 0.5]])
    for line, branch in _trace(sk):
        if branch and len(line) < 6:
            continue                                  # tiny spur left over from thinning
        if len(line) < 4:                             # a dot (i, j, ä, :, …)
            x = sum(p[0] for p in line) / len(line)
            y = sum(p[1] for p in line) / len(line)
            strokes.append([[round((x + inset_px) / ppu, 4), round((y + inset_px) / ppu + TOP, 4), 0.5]])
            continue
        pts = _rdp(line, 0.9)
        strokes.append([[round((x + inset_px) / ppu, 4), round((y + inset_px) / ppu + TOP, 4), 0.5]
                        for x, y in pts])
    return strokes or None


def import_image(path):
    """Returns (info, {(char, sample): strokes}) for one photographed template page."""
    import cv2
    img = _load(path)
    flat = straighten(img, find_markers(img))
    gray = cv2.cvtColor(flat, cv2.COLOR_BGR2GRAY)
    ratio = _lightness_ratio(gray)
    info = read_code(ratio)
    if not info:
        raise ImportError_("This doesn't look like a HandScript template page (the code at the "
                           "bottom couldn't be read). Use a sharper, straighter photo.")
    page, lang, groups, samples = info
    cells = cells_for(lang, groups, samples)[page * PER_PAGE:(page + 1) * PER_PAGE]
    inset = int(0.8 * PX_PER_MM)
    out = {}
    for i, cell in enumerate(cells):
        x, y, w, h = box_rect(i)
        x0, y0 = int(x * PX_PER_MM) + inset, int(y * PX_PER_MM) + inset
        x1, y1 = int((x + w) * PX_PER_MM) - inset, int((y + h) * PX_PER_MM) - inset
        st = extract_strokes(ratio[y0:y1, x0:x1], inset)
        if st:
            out[cell] = st
    return info, out
