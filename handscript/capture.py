"""First-start wizard and the drawing canvas used to collect handwriting samples."""
from __future__ import annotations

import unicodedata

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QSpinBox, QStackedWidget,
    QVBoxLayout, QWidget, QSizePolicy,
)

from . import charsets
from .profile import CAP, DESC, X_HEIGHT, Profile
from .render import paint_strokes

TOP = -1.35      # top of the writing box in units
BOTTOM = 0.7     # bottom of the writing box in units
SPAN = BOTTOM - TOP


class SampleCanvas(QWidget):
    """A box with guide lines where the user writes one sample of a character."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.strokes: list[list[list[float]]] = []
        self._cur = None
        self._tablet = False
        self.setMinimumSize(160, 200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCursor(Qt.CrossCursor)
        self.setAttribute(Qt.WA_StaticContents)

    # coordinate helpers -------------------------------------------------
    def ppu(self) -> float:
        return self.height() / SPAN

    def to_units(self, pos: QPointF):
        k = self.ppu()
        return pos.x() / k, pos.y() / k + TOP

    def y_px(self, u: float) -> float:
        return (u - TOP) * self.ppu()

    # input ---------------------------------------------------------------
    def _start(self, pos, pressure):
        x, y = self.to_units(pos)
        self._cur = [[round(x, 4), round(y, 4), round(pressure, 3)]]
        self.strokes.append(self._cur)
        self.update()

    def _move(self, pos, pressure):
        if self._cur is None:
            return
        x, y = self.to_units(pos)
        lx, ly, _ = self._cur[-1]
        if (x - lx) ** 2 + (y - ly) ** 2 < (0.006 ** 2):
            return
        self._cur.append([round(x, 4), round(y, 4), round(pressure, 3)])
        self.update()

    def _end(self):
        if self._cur is not None:
            self._cur = None
            self.changed.emit()

    def tabletEvent(self, e):
        self._tablet = True
        t = e.type()
        if t == e.Type.TabletPress:
            self._start(e.position(), e.pressure())
        elif t == e.Type.TabletMove:
            self._move(e.position(), e.pressure())
        elif t == e.Type.TabletRelease:
            self._end()
            self._tablet = False
        e.accept()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self._tablet:
            self._start(e.position(), 0.5)

    def mouseMoveEvent(self, e):
        if not self._tablet:
            self._move(e.position(), 0.5)

    def mouseReleaseEvent(self, e):
        if not self._tablet:
            self._end()

    def undo(self):
        if self.strokes:
            self.strokes.pop()
            self.update()
            self.changed.emit()

    def clear(self):
        self.strokes = []
        self.update()
        self.changed.emit()

    def set_strokes(self, strokes):
        self.strokes = [list(map(list, s)) for s in (strokes or [])]
        self.update()

    def is_empty(self):
        return not self.strokes

    # painting ------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#fffdf7"))
        w = self.width()
        guides = [
            (CAP, QColor(170, 170, 200), Qt.DashLine, "Capitals / ascenders"),
            (X_HEIGHT, QColor(160, 200, 160), Qt.DashLine, "x-height"),
            (0.0, QColor(70, 110, 200), Qt.SolidLine, "Baseline"),
            (DESC, QColor(200, 160, 160), Qt.DashLine, "Descenders"),
        ]
        f = p.font()
        f.setPointSize(7)
        p.setFont(f)
        for u, col, style, label in guides:
            y = self.y_px(u)
            p.setPen(QPen(col, 1.6 if style == Qt.SolidLine else 1, style))
            p.drawLine(QPointF(0, y), QPointF(w, y))
        p.setPen(QPen(QColor(200, 200, 200), 1))
        p.drawRect(QRectF(0.5, 0.5, w - 1, self.height() - 1))
        k = self.ppu()
        p.save()
        p.scale(k, k)
        p.translate(0, -TOP)
        paint_strokes(p, self.strokes, QColor("#1a2a6c"), 0.07, True)
        p.restore()


def describe(ch: str) -> str:
    try:
        name = unicodedata.name(ch).title()
    except ValueError:
        name = "Character"
    return name


class CapturePage(QWidget):
    """Shows one character at a time with N canvases."""
    finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.profile: Profile | None = None
        self.chars = ""
        self.index = 0
        lay = QVBoxLayout(self)

        top = QHBoxLayout()
        self.big = QLabel()
        bf = QFont()
        bf.setPointSize(54)
        self.big.setFont(bf)
        self.big.setMinimumWidth(110)
        self.big.setAlignment(Qt.AlignCenter)
        info = QVBoxLayout()
        self.title = QLabel()
        tf = QFont()
        tf.setPointSize(13)
        tf.setBold(True)
        self.title.setFont(tf)
        self.hint = QLabel(
            "Write the character once in every box, sitting on the blue baseline. "
            "Small letters reach the green line, capitals and tall letters the top line, "
            "and g, j, p, q, y go down to the bottom line.\n"
            "Enter = next · Ctrl+Z = undo stroke · Esc = clear all boxes")
        self.hint.setWordWrap(True)
        self.progress = QProgressBar()
        info.addWidget(self.title)
        info.addWidget(self.hint)
        info.addWidget(self.progress)
        top.addWidget(self.big)
        top.addLayout(info, 1)
        lay.addLayout(top)

        self.canvas_row = QHBoxLayout()
        lay.addLayout(self.canvas_row, 1)
        self.canvases: list[SampleCanvas] = []

        btns = QHBoxLayout()
        self.back_btn = QPushButton("◀ Back")
        self.clear_btn = QPushButton("Clear boxes")
        self.skip_btn = QPushButton("Skip character")
        self.next_btn = QPushButton("Next ▶")
        self.next_btn.setDefault(True)
        self.back_btn.clicked.connect(self.back)
        self.clear_btn.clicked.connect(self.clear)
        self.skip_btn.clicked.connect(self.skip)
        self.next_btn.clicked.connect(self.next)
        btns.addWidget(self.back_btn)
        btns.addStretch(1)
        btns.addWidget(self.clear_btn)
        btns.addWidget(self.skip_btn)
        btns.addWidget(self.next_btn)
        lay.addLayout(btns)

        self.setFocusPolicy(Qt.StrongFocus)
        for key, fn in ((Qt.Key_Return, self.next), (Qt.Key_Enter, self.next),
                        (Qt.Key_Escape, self.clear), (QKeySequence.Undo, self.undo)):
            sc = QShortcut(QKeySequence(key), self, fn)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
        self._last_canvas = None

    def start(self, profile: Profile, chars: str):
        self.profile = profile
        self.chars = chars
        self.index = 0
        for c in self.canvases:
            c.setParent(None)
        self.canvases = []
        for _ in range(profile.samples_per_char):
            c = SampleCanvas()
            c.setFocusPolicy(Qt.ClickFocus)
            c.changed.connect(lambda c=c: self._touched(c))
            self.canvases.append(c)
            self.canvas_row.addWidget(c)
        self.progress.setRange(0, len(chars))
        self._load()
        self.setFocus()

    def _touched(self, c):
        self._last_canvas = c

    def _load(self):
        ch = self.chars[self.index]
        self.big.setText(ch)
        self.title.setText(f"{describe(ch)}   ({self.index + 1} of {len(self.chars)})")
        self.progress.setValue(self.index)
        existing = self.profile.glyphs.get(ch, [])
        for i, c in enumerate(self.canvases):
            c.set_strokes(existing[i] if i < len(existing) else [])
        self.back_btn.setEnabled(self.index > 0)
        self.next_btn.setText("Finish ✔" if self.index == len(self.chars) - 1 else "Next ▶")
        self._last_canvas = None

    def _store(self):
        ch = self.chars[self.index]
        samples = [c.strokes for c in self.canvases if not c.is_empty()]
        if samples:
            self.profile.glyphs[ch] = samples

    def _advance(self):
        if self.index >= len(self.chars) - 1:
            self.progress.setValue(len(self.chars))
            self.finished.emit()
        else:
            self.index += 1
            self._load()

    def next(self):
        if all(c.is_empty() for c in self.canvases):
            if QMessageBox.question(self, "Nothing written",
                                    "You haven't written this character yet. Skip it?\n"
                                    "(Skipped characters are shown in a fallback font.)") != QMessageBox.Yes:
                return
        self._store()
        self._advance()

    def skip(self):
        self._advance()

    def back(self):
        self._store()
        if self.index > 0:
            self.index -= 1
            self._load()

    def clear(self):
        for c in self.canvases:
            c.clear()

    def undo(self):
        c = self._last_canvas or next((c for c in reversed(self.canvases) if not c.is_empty()), None)
        if c:
            c.undo()


class SetupWizard(QDialog):
    """First-start wizard. Also used later to (re)train selected characters."""

    def __init__(self, parent=None, profile: Profile | None = None, chars: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("HandScript – teach me your handwriting")
        self.resize(980, 620)
        self.profile = profile or Profile()
        self.stack = QStackedWidget()
        lay = QVBoxLayout(self)
        lay.addWidget(self.stack)

        # page 0: options ---------------------------------------------------
        opt = QWidget()
        ol = QVBoxLayout(opt)
        hello = QLabel(
            "<h2>Welcome to HandScript</h2>"
            "<p>To type in your handwriting, write each character a few times. "
            "Several samples per character make the result look natural, because "
            "HandScript mixes them as you type.</p>"
            "<p>Use a mouse, touchpad, touchscreen or (best) a pen tablet. "
            "You can redo any character later from the <b>Handwriting</b> menu.</p>"
            "<p>Can't write on your computer? Use <b>Write on paper and import a photo instead</b> below.</p>")
        hello.setWordWrap(True)
        ol.addWidget(hello)
        form = QFormLayout()
        self.name_edit = QLineEdit(self.profile.name)
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(list(charsets.LANGUAGES))
        self.lang_combo.setCurrentText(self.profile.language)
        self.samples_spin = QSpinBox()
        self.samples_spin.setRange(1, 6)
        self.samples_spin.setValue(self.profile.samples_per_char)
        form.addRow("Profile name:", self.name_edit)
        form.addRow("Language:", self.lang_combo)
        form.addRow("Samples per character:", self.samples_spin)
        ol.addLayout(form)
        gb = QGroupBox("Characters to write")
        gl = QVBoxLayout(gb)
        self.group_checks = {}
        for key, (label, _) in charsets.GROUPS.items():
            cb = QCheckBox(label)
            cb.setChecked(key in charsets.DEFAULT_GROUPS)
            cb.toggled.connect(self._update_count)
            self.group_checks[key] = cb
            gl.addWidget(cb)
        self.count_label = QLabel()
        gl.addWidget(self.count_label)
        ol.addWidget(gb)
        self.lang_combo.currentTextChanged.connect(self._update_count)
        self.samples_spin.valueChanged.connect(self._update_count)
        ol.addStretch(1)
        row = QHBoxLayout()
        photo = QPushButton("Write on paper and import a photo instead…")
        photo.setToolTip("Print a template, fill it in by hand and import a photo or scan of it")
        photo.clicked.connect(self._photo)
        row.addWidget(photo)
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        start = QPushButton("Start writing ▶")
        start.setDefault(True)
        start.clicked.connect(self._begin)
        row.addWidget(cancel)
        row.addWidget(start)
        ol.addLayout(row)
        self.stack.addWidget(opt)

        # page 1: capture ---------------------------------------------------
        self.capture = CapturePage()
        self.capture.finished.connect(self._done)
        self.stack.addWidget(self.capture)
        self._update_count()

        if chars:  # retrain mode: go straight to capture
            self.stack.setCurrentIndex(1)
            self.capture.start(self.profile, chars)

    def _photo(self):
        from .photo_ui import PhotoImportDialog
        dlg = PhotoImportDialog(self, None)
        dlg.new_name.setText(self.name_edit.text().strip() or "My handwriting")
        dlg.lang.setCurrentText(self.lang_combo.currentText())
        if dlg.exec() and dlg.result_profile:
            self.profile = dlg.result_profile
            self.accept()

    def _chars(self):
        groups = [k for k, cb in self.group_checks.items() if cb.isChecked()]
        return charsets.characters_for(self.lang_combo.currentText(), groups)

    def _update_count(self, *_):
        n = len(self._chars())
        self.count_label.setText(
            f"{n} characters × {self.samples_spin.value()} samples = {n * self.samples_spin.value()} drawings "
            f"(roughly {max(1, round(n * self.samples_spin.value() * 4 / 60))} minutes)")

    def _begin(self):
        chars = self._chars()
        if not chars:
            QMessageBox.warning(self, "No characters", "Choose at least one group of characters.")
            return
        self.profile.name = self.name_edit.text().strip() or "My handwriting"
        self.profile.language = self.lang_combo.currentText()
        self.profile.samples_per_char = self.samples_spin.value()
        self.stack.setCurrentIndex(1)
        self.capture.start(self.profile, chars)

    def _done(self):
        if not self.profile.glyphs:
            QMessageBox.warning(self, "No samples", "You didn't write any characters.")
            return
        self.profile.save()
        self.accept()

    def reject(self):
        if self.stack.currentIndex() == 1 and self.profile.glyphs:
            r = QMessageBox.question(
                self, "Stop writing?",
                "Save the characters you have written so far?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                return
            if r == QMessageBox.Save:
                self.capture._store()
                self.profile.save()
                self.accept()
                return
        super().reject()
