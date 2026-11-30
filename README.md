# HandScript – type in your own handwriting

HandScript is a desktop app for **Windows and Linux**. On the first start it asks you to write
every character of your language a few times. After that, anything you type is shown in your
handwriting, and you can export the pages as **PDF, Word (.docx), PNG, SVG or plain text**.
You can also export your handwriting as an installable **font (.ttf)**.

## Run it

**Quickest option (needs Python 3.10+ installed):**

| | |
|---|---|
| Windows | double-click `run_windows.bat` |
| Linux   | `./run_linux.sh` |

The first run installs the three dependencies (PySide6, python-docx, fontTools) into a local `.venv`.

**Build a standalone app (no Python needed afterwards):**

| | |
|---|---|
| Windows | double-click `build_windows.bat` → `dist\HandScript\HandScript.exe` |
| Linux   | `./build_linux.sh` → `dist/HandScript/HandScript` (also adds a menu entry) |

PyInstaller can't cross-compile, so build the Windows version on Windows and the Linux version on Linux.
You can also push the folder to GitHub: `.github/workflows/build.yml` builds both versions automatically,
and you can download them from the Actions tab.

## How it works

1. **First start:** pick a profile name, your language (English, German, French, Spanish, Italian,
   Portuguese, Dutch, Swedish, Danish/Norwegian, Polish, Czech, Slovenian or Turkish), how many samples
   per character (default 3) and which character groups to write. Then write each character in the
   boxes. Keep it on the blue baseline, small letters reach the green line, capitals the top line, and
   descenders (g, j, p, q, y) go to the bottom line.
   Keys: **Enter** = next, **Ctrl+Z** = undo stroke, **Esc** = clear boxes.
2. **Write:** type on the left, and the right shows the pages in your handwriting. Each letter
   randomly uses one of your samples, with a little natural wobble, so repeated letters don't look
   copy-pasted. **Shuffle** (Ctrl+R) gives a new variation.
3. **Adjust** in the *Appearance* panel: letter size, line, letter and word spacing, pen thickness,
   ink colour, paper (lined, blank, grid), A4 or Letter, margins, how much variation, pen pressure.
4. **Export** (File → Export or the toolbar):
   - **PDF**: vector, sharp at any zoom.
   - **Word (.docx)**: each page is a full-page picture, so it looks exactly like the preview.
     The typed text is stored as hidden text, so it stays searchable.
   - **PNG / SVG**: one file per page.
   - **TXT**: the plain typed text.
   - **Font (.ttf)**: install it and type in your handwriting in Word, LibreOffice and other
     programs. A font holds one shape per letter, so it uses your first sample.

Characters you haven't written yet are shown in a fallback font. The status bar lists them, and
**Write missing characters…** lets you add them. *Handwriting → Redo / add characters…* redraws any
character. You can keep several handwriting profiles and back them up or import them.

Profiles are stored in `%APPDATA%\HandScript\HandScript\profiles` on Windows and in
`~/.local/share/HandScript/HandScript/profiles` on Linux.
