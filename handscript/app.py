"""Main window: type on the left, see your handwriting on the right, export."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDockWidget, QDoubleSpinBox,
    QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QSlider, QSplitter, QToolBar, QWidget,
    QVBoxLayout, QToolButton, QMenu,
)

from . import __version__, export, fontgen
from .updater import Updater
from . import sharedfont
from .capture import SetupWizard
from .profile import Profile, Settings, data_dir, list_profiles, migrate_data
from .render import PAPERS, GlyphCache, layout_text, missing_chars, paint_page

APP_NAME = "HandScript"


class PreviewWidget(QWidget):
    """Draws all pages stacked vertically, scaled to the available width."""

    GAP = 18

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout_ = None
        self.cache = None
        self.settings = None
        self.zoom = 1.0
        self.setAttribute(Qt.WA_OpaquePaintEvent)

    def set_data(self, lay, cache, settings, avail_width):
        self.layout_, self.cache, self.settings = lay, cache, settings
        self.zoom = max(0.2, (avail_width - 2 * self.GAP) / lay.page_w)
        h = len(lay.pages) * (lay.page_h * self.zoom + self.GAP) + self.GAP
        self.setFixedSize(int(avail_width), int(h))
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(ev.rect(), QColor("#d9dce3"))
        if not self.layout_:
            return
        lay, z = self.layout_, self.zoom
        ph = lay.page_h * z
        x = (self.width() - lay.page_w * z) / 2
        for i in range(len(lay.pages)):
            y = self.GAP + i * (ph + self.GAP)
            r = QRectF(x, y, lay.page_w * z, ph)
            if not r.intersects(QRectF(ev.rect())):
                continue
            p.fillRect(r.translated(3, 3), QColor(0, 0, 0, 40))
            p.save()
            p.translate(x, y)
            p.scale(z, z)
            p.setClipRect(QRectF(0, 0, lay.page_w, lay.page_h))
            paint_page(p, lay, i, self.cache, self.settings)
            p.restore()
            p.setPen(QColor("#666"))
            p.drawText(QRectF(x, y + ph - 18, lay.page_w * z - 8, 16),
                       Qt.AlignRight | Qt.AlignVCenter, f"{i + 1} / {len(lay.pages)}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        migrate_data(self.settings, __version__)
        self.updater = Updater(self, self.settings)
        self.profile: Profile | None = None
        self.cache: GlyphCache | None = None
        self.lay = None
        self.current_file = ""
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(make_icon())
        self.resize(1280, 820)

        self.editor = QPlainTextEdit()
        ef = QFont("monospace")
        ef.setStyleHint(QFont.TypeWriter)
        ef.setPointSize(12)
        self.editor.setFont(ef)
        self.editor.setPlaceholderText("Type here – it appears in your handwriting on the right.")
        self.preview = PreviewWidget()
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.preview)
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignHCenter)
        self.scroll.setStyleSheet("QScrollArea{background:#d9dce3;border:none}")
        split = QSplitter()
        split.addWidget(self.editor)
        split.addWidget(self.scroll)
        split.setSizes([480, 800])
        self.setCentralWidget(split)

        self.timer = QTimer(self, singleShot=True, interval=200)
        self.timer.timeout.connect(self.refresh)
        self.editor.textChanged.connect(self._text_changed)
        self.scroll.viewport().installEventFilter(self)

        self._build_actions()
        self._build_settings_dock()
        self.missing_label = QLabel()
        self.missing_btn = QPushButton("Write missing characters…")
        self.missing_btn.clicked.connect(self.train_missing)
        self.statusBar().addPermanentWidget(self.missing_label)
        self.statusBar().addPermanentWidget(self.missing_btn)
        self.missing_btn.hide()

        draft = os.path.join(data_dir(), "draft.txt")
        if os.path.exists(draft):
            with open(draft, encoding="utf-8") as f:
                self.editor.setPlainText(f.read())
        else:
            self.editor.setPlainText(
                "Hello!\n\nThis is my own handwriting, typed on a keyboard.\n"
                "The quick brown fox jumps over the lazy dog. 0123456789")

    # setup ----------------------------------------------------------------
    def ensure_profile(self) -> bool:
        path = self.settings.profile_path
        if not path or not os.path.exists(path):
            profiles = list_profiles()
            path = profiles[0] if profiles else ""
        if path:
            self.load_profile(path)
            return True
        wiz = SetupWizard(self)
        if wiz.exec():
            self.load_profile(wiz.profile.path)
            return True
        return False

    def load_profile(self, path):
        self.profile = Profile.load(path)
        self.settings.profile_path = path
        self.settings.save()
        self.cache = GlyphCache(self.profile)
        self._fill_profile_combo()
        self.refresh()
        try:
            sharedfont.export_shared_font(self.profile, self.settings)
        except Exception as e:  # the editor must keep working even if the font can't be built
            self.statusBar().showMessage(f"Couldn't update the shared Handwriting font: {e}", 8000)

    def _fill_profile_combo(self):
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for p in list_profiles():
            try:
                name = Profile.load(p).name
            except Exception:
                continue
            self.profile_combo.addItem(name, p)
            if p == self.settings.profile_path:
                self.profile_combo.setCurrentIndex(self.profile_combo.count() - 1)
        self.profile_combo.blockSignals(False)

    def _build_actions(self):
        tb = QToolBar("Main")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)
        mb = self.menuBar()

        def act(text, slot, shortcut=None, menu=None, toolbar=False):
            a = QAction(text, self)
            a.triggered.connect(slot)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            if menu is not None:
                menu.addAction(a)
            if toolbar:
                tb.addAction(a)
            return a

        fm = mb.addMenu("&File")
        act("New", self.new_doc, QKeySequence.New, fm, True)
        act("Open text…", self.open_doc, QKeySequence.Open, fm, True)
        act("Save text", self.save_doc, QKeySequence.Save, fm, True)
        act("Save text as…", lambda: self.save_doc(True), QKeySequence.SaveAs, fm)
        fm.addSeparator()
        em = fm.addMenu("Export")
        exports = [
            ("PDF document (.pdf)…", "pdf", "Ctrl+E"),
            ("Word document (.docx)…", "docx", None),
            ("PNG image(s)…", "png", None),
            ("SVG vector image(s)…", "svg", None),
            ("Plain text (.txt)…", "txt", None),
        ]
        for text, kind, sc in exports:
            act(text, lambda _=False, k=kind: self.export(k), sc, em)
        em.addSeparator()
        act("My handwriting as a font (.ttf)…", self.export_font, None, em)
        btn = QToolButton()
        btn.setText("Export")
        btn.setMenu(em)
        btn.setPopupMode(QToolButton.InstantPopup)
        btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        tb.addWidget(btn)
        fm.addSeparator()
        act("Quit", self.close, QKeySequence.Quit, fm)

        hm = mb.addMenu("&Handwriting")
        act("Import from a photo of my handwriting…", self.import_photo, None, hm)
        act("Redo / add characters…", self.train_chars, None, hm)
        act("Write characters missing from this text…", self.train_missing, None, hm)
        act("Redo all characters (new setup)…", self.new_profile_same_name, None, hm)
        hm.addSeparator()
        act("New handwriting profile…", self.new_profile, None, hm)
        act("Import profile…", self.import_profile, None, hm)
        act("Export profile (backup)…", self.export_profile, None, hm)
        act("Delete this profile…", self.delete_profile, None, hm)

        tb.addSeparator()
        tb.addWidget(QLabel(" Handwriting: "))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(170)
        self.profile_combo.currentIndexChanged.connect(
            lambda i: i >= 0 and self.load_profile(self.profile_combo.itemData(i)))
        tb.addWidget(self.profile_combo)
        act("Shuffle", self.reshuffle, "Ctrl+R", None, True).setToolTip(
            "Pick different samples of your letters (new random variation)")

        vm = mb.addMenu("&View")
        self.view_menu = vm
        helpm = mb.addMenu("&Help")
        act("Check for updates…", lambda: self.updater.check(silent=False), None, helpm)
        auto = QAction("Check for updates at startup", self, checkable=True)
        auto.setChecked(self.settings.check_updates)
        auto.toggled.connect(lambda v: self._set("check_updates", v))
        helpm.addAction(auto)
        act("Open data folder (handwriting, settings, backups)", self.open_data_dir, None, helpm)
        helpm.addSeparator()
        act("About HandScript", self.about, None, helpm)

    def _build_settings_dock(self):
        st = self.settings
        dock = QDockWidget("Appearance", self)
        dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        w = QWidget()
        form = QFormLayout(w)

        def dspin(attr, lo, hi, step, dec=2, suffix=""):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setSingleStep(step)
            sp.setDecimals(dec)
            sp.setSuffix(suffix)
            sp.setValue(getattr(st, attr))
            sp.valueChanged.connect(lambda v: self._set(attr, v))
            return sp

        self.size_spin = dspin("size_pt", 5, 60, 0.5, 1, " pt")
        form.addRow("Letter size:", self.size_spin)
        self.spacing_spin = dspin("line_spacing", 1.2, 5, 0.1, 2, " ×")
        form.addRow("Line spacing:", self.spacing_spin)
        form.addRow("Letter spacing:", dspin("letter_spacing", -0.2, 0.6, 0.01))
        form.addRow("Word spacing:", dspin("word_spacing", 0.1, 1.5, 0.02))
        form.addRow("Pen thickness:", dspin("pen_width", 0.02, 0.3, 0.005, 3))
        form.addRow("Page margin:", dspin("margin_mm", 5, 50, 1, 0, " mm"))

        var = QSlider(Qt.Horizontal)
        var.setRange(0, 150)
        var.setValue(int(st.variation * 100))
        var.valueChanged.connect(lambda v: self._set("variation", v / 100))
        form.addRow("Natural variation:", var)

        self.ink_btn = QPushButton()
        self._update_ink_btn()
        self.ink_btn.clicked.connect(self.pick_ink)
        form.addRow("Ink colour:", self.ink_btn)

        paper = QComboBox()
        for key, label, _ in PAPERS:
            paper.addItem(label, key)
        paper.setCurrentIndex(max(0, paper.findData(st.paper)))
        paper.currentIndexChanged.connect(lambda i: (self._set("paper", paper.itemData(i)),
                                                     self._update_spacing_state()))
        form.addRow("Paper:", paper)

        al = QCheckBox("Align handwriting to the lines")
        al.setToolTip("Puts every letter exactly on the baseline and every line of text "
                      "on a line of the paper (also on grid and ruled paper).")
        al.setChecked(st.align_to_lines)
        al.toggled.connect(lambda v: (self._set("align_to_lines", v), self._update_spacing_state()))
        form.addRow("", al)
        self.fit_btn = QPushButton("Fit letter size to the lines")
        self.fit_btn.clicked.connect(self.fit_size)
        form.addRow("", self.fit_btn)

        size = QComboBox()
        size.addItems(["A4", "Letter"])
        size.setCurrentText(st.page_size)
        size.currentTextChanged.connect(lambda v: self._set("page_size", v))
        form.addRow("Page size:", size)

        pr = QCheckBox("Use pen pressure")
        pr.setChecked(st.use_pressure)
        pr.toggled.connect(lambda v: self._set("use_pressure", v))
        form.addRow("", pr)

        self.paper_export = QCheckBox("Include paper lines in exports")
        self.paper_export.setChecked(True)
        form.addRow("", self.paper_export)

        dock.setWidget(w)
        self._update_spacing_state()
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)
        self.view_menu.addAction(dock.toggleViewAction())

    # behaviour --------------------------------------------------------------
    def _set(self, attr, value):
        setattr(self.settings, attr, value)
        self.settings.save()
        self.timer.start()

    def _update_spacing_state(self):
        fixed = {k: v for k, _, v in PAPERS}.get(self.settings.paper)
        locked = bool(fixed) and self.settings.align_to_lines
        self.spacing_spin.setEnabled(not locked)
        if hasattr(self, "fit_btn"):
            self.fit_btn.setEnabled(bool(fixed) or self.settings.paper == "grid")
        self.spacing_spin.setToolTip("Set by the ruled paper while 'Align to lines' is on" if locked
                                     else "Distance between lines, in capital-letter heights"
                                     + (" (rounded to whole grid squares)" if self.settings.paper == "grid"
                                        and self.settings.align_to_lines else ""))

    def fit_size(self):
        from .render import GRID_MM, MM
        fixed = {k: v for k, _, v in PAPERS}.get(self.settings.paper)
        if fixed:
            self.size_spin.setValue(round(fixed * MM * 0.52 * 2) / 2)
        elif self.settings.paper == "grid":   # one line every two squares
            self.size_spin.setValue(round(2 * GRID_MM * MM / self.settings.line_spacing * 2) / 2)

    def open_data_dir(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(data_dir()))

    def _update_ink_btn(self):
        pm = QPixmap(40, 14)
        pm.fill(QColor(self.settings.ink))
        self.ink_btn.setIcon(QIcon(pm))
        self.ink_btn.setText(self.settings.ink)

    def pick_ink(self):
        c = QColorDialog.getColor(QColor(self.settings.ink), self, "Ink colour")
        if c.isValid():
            self._set("ink", c.name())
            self._update_ink_btn()

    def reshuffle(self):
        self._set("seed", self.settings.seed + 1)

    def _text_changed(self):
        self.timer.start()

    def eventFilter(self, obj, ev):
        if obj is self.scroll.viewport() and ev.type() == ev.Type.Resize:
            self.timer.start()
        return super().eventFilter(obj, ev)

    def refresh(self):
        if not self.profile:
            return
        text = self.editor.toPlainText()
        self.lay = layout_text(text, self.cache, self.settings)
        self.preview.set_data(self.lay, self.cache, self.settings, self.scroll.viewport().width())
        miss = missing_chars(text, self.profile)
        if miss:
            shown = miss if len(miss) <= 20 else miss[:20] + "…"
            self.missing_label.setText(f"Not in your handwriting yet: {shown}")
            self.missing_btn.show()
        else:
            self.missing_label.setText("")
            self.missing_btn.hide()
        self.statusBar().showMessage(
            f"{self.profile.name} · {len(self.lay.pages)} page(s) · {len(text)} characters")
        try:
            with open(os.path.join(data_dir(), "draft.txt"), "w", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            pass

    # documents ---------------------------------------------------------------
    def _dir(self):
        return self.settings.last_dir or os.path.expanduser("~")

    def _remember_dir(self, path):
        self.settings.last_dir = os.path.dirname(path)
        self.settings.save()

    def new_doc(self):
        self.editor.clear()
        self.current_file = ""

    def open_doc(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open text", self._dir(),
                                              "Text files (*.txt *.md);;All files (*)")
        if path:
            with open(path, encoding="utf-8", errors="replace") as f:
                self.editor.setPlainText(f.read())
            self.current_file = path
            self._remember_dir(path)

    def save_doc(self, save_as=False):
        path = self.current_file
        if save_as or not path:
            path, _ = QFileDialog.getSaveFileName(self, "Save text", self._dir(), "Text (*.txt)")
            if not path:
                return
            if not os.path.splitext(path)[1]:
                path += ".txt"
        export.export_txt(path, self.editor.toPlainText())
        self.current_file = path
        self._remember_dir(path)
        self.statusBar().showMessage(f"Saved {path}", 4000)

    def export(self, kind):
        if not self.lay:
            return
        filters = {"pdf": "PDF (*.pdf)", "docx": "Word document (*.docx)",
                   "png": "PNG image (*.png)", "svg": "SVG image (*.svg)", "txt": "Text (*.txt)"}
        base = os.path.splitext(os.path.basename(self.current_file))[0] if self.current_file else "handwriting"
        path, _ = QFileDialog.getSaveFileName(self, f"Export {kind.upper()}",
                                              os.path.join(self._dir(), f"{base}.{kind}"), filters[kind])
        if not path:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
        self._remember_dir(path)
        paper = self.paper_export.isChecked()
        text = self.editor.toPlainText()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if kind == "pdf":
                export.export_pdf(path, self.lay, self.cache, self.settings, paper)
                files = [path]
            elif kind == "docx":
                export.export_docx(path, self.lay, self.cache, self.settings, text, paper=paper)
                files = [path]
            elif kind == "png":
                files = export.export_png(path, self.lay, self.cache, self.settings, paper=paper)
            elif kind == "svg":
                files = export.export_svg(path, self.lay, self.cache, self.settings, paper=paper)
            else:
                export.export_txt(path, text)
                files = [path]
        except Exception as e:  # show the error instead of crashing
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Export failed", str(e))
            return
        QApplication.restoreOverrideCursor()
        msg = files[0] if len(files) == 1 else f"{len(files)} files ({os.path.basename(files[0])} …)"
        self.statusBar().showMessage(f"Exported {msg}", 6000)

    def export_font(self):
        if not self.profile:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export font", os.path.join(self._dir(), "MyHandwriting.ttf"), "TrueType font (*.ttf)")
        if not path:
            return
        if not path.lower().endswith(".ttf"):
            path += ".ttf"
        try:
            fam = fontgen.build_font(self.profile, path, self.settings.pen_width,
                                     self.settings.letter_spacing, self.settings.word_spacing)
        except Exception as e:
            QMessageBox.critical(self, "Font export failed", str(e))
            return
        self._remember_dir(path)
        QMessageBox.information(
            self, "Font exported",
            f"Saved the font “{fam}” to\n{path}\n\n"
            "Install it (Windows: right-click → Install; Linux: copy to ~/.local/share/fonts) "
            "and you can pick it in Word, LibreOffice or any other program.\n\n"
            "A font can only hold one shape per letter, so it uses your first sample of each.")

    # profiles ------------------------------------------------------------------
    def _run_wizard(self, profile=None, chars=None):
        wiz = SetupWizard(self, profile, chars)
        if wiz.exec():
            self.load_profile(wiz.profile.path)

    def import_photo(self):
        from .photo_ui import PhotoImportDialog
        dlg = PhotoImportDialog(self, self.profile, self._dir())
        if dlg.exec() and dlg.result_profile:
            self.load_profile(dlg.result_profile.path)

    def train_chars(self):
        if not self.profile:
            return
        chars, ok = QInputDialog.getText(
            self, "Redo / add characters",
            "Type the characters you want to write (again), e.g.  aeg€@ :")
        chars = "".join(dict.fromkeys(c for c in chars if not c.isspace()))
        if ok and chars:
            self._run_wizard(self.profile, chars)

    def train_missing(self):
        if not self.profile:
            return
        miss = missing_chars(self.editor.toPlainText(), self.profile)
        if miss:
            self._run_wizard(self.profile, miss)

    def new_profile(self):
        self._run_wizard(Profile(name=f"Handwriting {len(list_profiles()) + 1}"))

    def new_profile_same_name(self):
        if not self.profile:
            return
        if QMessageBox.question(self, "Redo all", "Write every character again? "
                                "Your current samples are replaced as you go.") == QMessageBox.Yes:
            self._run_wizard(Profile(name=self.profile.name, language=self.profile.language,
                                     samples_per_char=self.profile.samples_per_char,
                                     glyphs=dict(self.profile.glyphs)))

    def import_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import profile", self._dir(), "HandScript profile (*.json)")
        if not path:
            return
        try:
            prof = Profile.load(path)
        except Exception as e:
            QMessageBox.critical(self, "Import failed", str(e))
            return
        while os.path.exists(prof.path):
            prof.name += " (imported)"
        prof.save()
        self.load_profile(prof.path)

    def export_profile(self):
        if not self.profile:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export profile",
                                              os.path.join(self._dir(), f"{self.profile.name}.json"),
                                              "HandScript profile (*.json)")
        if path:
            self.profile.save(path)

    def delete_profile(self):
        if not self.profile:
            return
        if QMessageBox.question(self, "Delete profile",
                                f"Delete the handwriting “{self.profile.name}”? This can't be undone.") != QMessageBox.Yes:
            return
        os.remove(self.profile.path)
        self.profile = None
        self.settings.profile_path = ""
        if not self.ensure_profile():
            self.close()

    def about(self):
        QMessageBox.about(self, "About HandScript",
                          f"<h3>HandScript {__version__}</h3>"
                          "<p>Type in your own handwriting.</p>"
                          f"<p>Your handwriting profiles are stored in:<br><code>{data_dir()}</code></p>")


def make_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#1a2a6c"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 14, 14)
    f = QFont("serif")
    f.setItalic(True)
    f.setPixelSize(44)
    p.setFont(f)
    p.setPen(QColor("white"))
    p.drawText(pm.rect(), Qt.AlignCenter, "Aa")
    p.end()
    return QIcon(pm)


def cli(argv) -> int | None:
    """Command line: HandScript --export-font [PATH] [--profile NAME]  |  --version"""
    if "--version" in argv:
        print(__version__)
        return 0
    if "--export-font" not in argv:
        return None
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication(argv[:1])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    i = argv.index("--export-font")
    out = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else None
    st = Settings.load()
    path = st.profile_path
    if "--profile" in argv:
        want = argv[argv.index("--profile") + 1]
        path = next((p for p in list_profiles() if Profile.load(p).name == want or p == want), "")
    if not path or not os.path.exists(path):
        profiles = list_profiles()
        path = profiles[0] if profiles else ""
    if not path:
        print("No handwriting profile yet. Start HandScript to create one.", file=sys.stderr)
        return 2
    prof = Profile.load(path)
    if out:
        fontgen.build_font(prof, out, st.pen_width, st.letter_spacing, st.word_spacing,
                           family=sharedfont.FAMILY)
    else:
        out = sharedfont.export_shared_font(prof, st, force=True)
    sharedfont.write_app_location()
    print(out)
    return 0 if out else 1


def main():
    code = cli(sys.argv)
    if code is not None:
        return code
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setWindowIcon(make_icon())
    w = MainWindow()
    sharedfont.write_app_location()
    if not w.ensure_profile():
        return 0
    w.show()
    if w.settings.check_updates:
        QTimer.singleShot(1500, lambda: w.updater.check(silent=True))
    return app.exec()
