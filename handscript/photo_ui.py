"""Dialog: create handwriting from photos/scans of a filled-in paper template."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QProgressDialog, QPushButton, QRadioButton, QScrollArea,
    QSpinBox, QVBoxLayout,
)

from . import charsets, photoimport as PI
from .profile import Profile, Settings
from .render import GlyphCache, layout_text
from .export import render_image

SAMPLE_TEXT = "The quick brown fox jumps over the lazy dog.\nGrüße! 0123456789 (Äpfel, Öl & Übermut?)"


class PhotoImportDialog(QDialog):
    def __init__(self, parent=None, current: Profile | None = None, start_dir: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Handwriting from a photo")
        self.resize(760, 680)
        self.current = current
        self.start_dir = start_dir or os.path.expanduser("~")
        self.result_profile: Profile | None = None
        self.found: dict = {}          # char -> {sample_index: strokes}
        self.samples = 1

        lay = QVBoxLayout(self)
        intro = QLabel(
            "<p>Can't write on your computer? Write on paper instead:</p>"
            "<ol><li><b>Save the template</b> and print it (A4, 100% scale).</li>"
            "<li>Write each character in its box with a dark pen.</li>"
            "<li><b>Photograph or scan</b> every page (flat, whole page visible, good light) "
            "and import the pictures here.</li></ol>")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        tg = QGroupBox("1. Template")
        tf = QFormLayout(tg)
        self.lang = QComboBox()
        self.lang.addItems(list(charsets.LANGUAGES))
        self.lang.setCurrentText(current.language if current else "English")
        self.samples_spin = QSpinBox()
        self.samples_spin.setRange(1, 4)
        self.samples_spin.setValue(2)
        tf.addRow("Language:", self.lang)
        tf.addRow("Samples per character:", self.samples_spin)
        self.groups = {}
        row = QHBoxLayout()
        for key, (label, _) in charsets.GROUPS.items():
            cb = QCheckBox(label.replace(" letters", "").replace("Language-specific", "Language"))
            cb.setChecked(key in charsets.DEFAULT_GROUPS)
            cb.toggled.connect(self._update_pages)
            self.groups[key] = cb
            row.addWidget(cb)
        tf.addRow("Characters:", row)
        self.pages_label = QLabel()
        save = QPushButton("Save printable template (PDF)…")
        save.clicked.connect(self.save_template)
        h = QHBoxLayout()
        h.addWidget(save)
        h.addWidget(self.pages_label, 1)
        tf.addRow(h)
        self.lang.currentTextChanged.connect(self._update_pages)
        self.samples_spin.valueChanged.connect(self._update_pages)
        lay.addWidget(tg)

        ig = QGroupBox("2. Import photos or scans")
        il = QVBoxLayout(ig)
        b = QPushButton("Choose pictures… (JPG / PNG, one per page, several at once is fine)")
        b.clicked.connect(self.import_photos)
        il.addWidget(b)
        self.status = QLabel("No pictures imported yet.")
        self.status.setWordWrap(True)
        il.addWidget(self.status)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        sc = QScrollArea()
        sc.setWidget(self.preview)
        sc.setWidgetResizable(True)
        sc.setMinimumHeight(170)
        il.addWidget(sc, 1)
        lay.addWidget(ig, 1)

        sg = QGroupBox("3. Save")
        sf = QFormLayout(sg)
        self.new_radio = QRadioButton("New handwriting profile:")
        self.new_name = QLineEdit("My handwriting (photo)")
        self.merge_radio = QRadioButton(
            f"Add to / replace in “{current.name}”" if current else "Add to current profile")
        self.merge_radio.setEnabled(current is not None)
        (self.merge_radio if current else self.new_radio).setChecked(True)
        h2 = QHBoxLayout()
        h2.addWidget(self.new_radio)
        h2.addWidget(self.new_name, 1)
        sf.addRow(h2)
        sf.addRow(self.merge_radio)
        lay.addWidget(sg)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.save_btn = QPushButton("Save handwriting")
        self.save_btn.setEnabled(False)
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self.save)
        btns.addWidget(cancel)
        btns.addWidget(self.save_btn)
        lay.addLayout(btns)
        self._update_pages()

    def _sel_groups(self):
        return [k for k, cb in self.groups.items() if cb.isChecked()]

    def _update_pages(self, *_):
        g = self._sel_groups()
        n = PI.page_count(self.lang.currentText(), g, self.samples_spin.value()) if g else 0
        cells = len(PI.cells_for(self.lang.currentText(), g, self.samples_spin.value())) if g else 0
        self.pages_label.setText(f"{n} page(s), {cells} boxes")

    def save_template(self):
        g = self._sel_groups()
        if not g:
            QMessageBox.warning(self, "No characters", "Choose at least one group of characters.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save template",
                                              os.path.join(self.start_dir, "HandScript template.pdf"),
                                              "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        n = PI.save_template_pdf(path, self.lang.currentText(), g, self.samples_spin.value())
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        self.status.setText(f"Template saved ({n} pages): {path}\nPrint it, fill it in, then import the pictures.")

    def import_photos(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Choose photos or scans of the filled-in template", self.start_dir,
            "Images (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp);;All files (*)")
        if not files:
            return
        prog = QProgressDialog("Reading your handwriting…", "Cancel", 0, len(files), self)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(0)
        errors, pages, expected = [], set(), None
        for i, f in enumerate(files):
            prog.setValue(i)
            prog.setLabelText(f"Reading {os.path.basename(f)}…")
            QApplication.processEvents()
            if prog.wasCanceled():
                break
            try:
                info, cells = PI.import_image(f)
            except PI.ImportError_ as e:
                errors.append(f"{os.path.basename(f)}: {e}")
                continue
            except Exception as e:  # unexpected problem with one file shouldn't stop the rest
                errors.append(f"{os.path.basename(f)}: {e}")
                continue
            page, lang, groups, samples = info
            expected = (lang, groups, samples)
            self.samples = max(self.samples, samples)
            pages.add(page)
            for (ch, s), strokes in cells.items():
                self.found.setdefault(ch, {})[s] = strokes
        prog.setValue(len(files))
        self._show(errors, pages, expected)

    def _show(self, errors, pages, expected):
        msg = []
        if self.found:
            msg.append(f"Read {len(self.found)} characters "
                       f"({sum(len(v) for v in self.found.values())} samples).")
        if expected:
            self.lang.setCurrentText(expected[0])   # the template knows its language
            n = PI.page_count(*expected)
            missing_pages = [str(p + 1) for p in range(n) if p not in pages]
            if missing_pages:
                msg.append(f"Template pages not imported yet: {', '.join(missing_pages)}.")
            empty = [c for c in charsets.characters_for(expected[0], expected[1]) if c not in self.found]
            if empty and not missing_pages:
                msg.append("Empty boxes (shown in a fallback font later): " + " ".join(empty))
        if errors:
            msg.append("Problems:\n• " + "\n• ".join(errors))
        self.status.setText("\n".join(msg) or "No handwriting found in these pictures.")
        self.save_btn.setEnabled(bool(self.found))
        if self.found:
            prof = self._build_profile(preview=True)
            st = Settings()
            st.paper = "lined"
            st.size_pt = 16
            st.margin_mm = 8
            c = GlyphCache(prof)
            lay = layout_text(SAMPLE_TEXT, c, st)
            img = render_image(lay, 0, c, st, dpi=96)
            h = int((8 * 72 / 25.4 + st.line_spacing * st.size_pt * 3.4) * 96 / 72)
            self.preview.setPixmap(QPixmap.fromImage(img.copy(0, 0, img.width(), h)))

    def _build_profile(self, preview=False) -> Profile:
        glyphs = {ch: [v[k] for k in sorted(v)] for ch, v in self.found.items()}
        if not preview and self.merge_radio.isChecked() and self.current:
            prof = self.current
            prof.glyphs.update(glyphs)
            prof.samples_per_char = max(prof.samples_per_char, self.samples)
            return prof
        lang = self.lang.currentText()
        return Profile(name=self.new_name.text().strip() or "My handwriting (photo)",
                       language=lang, samples_per_char=self.samples, glyphs=glyphs)

    def save(self):
        prof = self._build_profile()
        if not (self.merge_radio.isChecked() and self.current):
            while os.path.exists(prof.path):
                prof.name += " 2"
        prof.save()
        self.result_profile = prof
        self.accept()
