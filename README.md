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

**Align to lines** (on by default) puts every letter exactly on the baseline, even if you wrote it
a bit too high or low during setup, and puts every line of text on a line of the paper.
Choose between lined paper, ruled presets (DIN Lineatur 27 8 mm, US college or wide ruled), 5 mm grid
or blank paper. **Fit letter size to the lines** sizes your writing to the ruling.

**Can't write on your computer?** In the first-start window click *Write on paper and import a photo
instead*, or later use *Handwriting → Import from a photo of my handwriting*. Save the template PDF,
print it at 100%, and write each character in its box with a dark pen. Then photograph or scan the pages
(flat, whole page visible) and import the pictures. You can import several pages at once, in any order.

Characters you haven't written yet are shown in a fallback font. The status bar lists them, and
**Write missing characters…** lets you add them. *Handwriting → Redo / add characters…* redraws any
character. You can keep several handwriting profiles and back them up or import them.

Profiles are stored in `%APPDATA%\HandScript\HandScript\profiles` on Windows and in
`~/.local/share/HandScript/HandScript/profiles` on Linux.

## Obsidian plugin

The `obsidian-plugin` folder (also attached to every release as `handscript-obsidian-plugin.zip`)
adds your handwriting to Obsidian as a font called **Handwriting**:

- It reads the font HandScript keeps up to date (`fonts/Handwriting.ttf` in the data folder) and
  installs it for your user, so it appears in *Settings → Appearance → Font*. Restart Obsidian once after
  the first install.
- If you change your handwriting in HandScript, the font in Obsidian updates by itself within a few seconds.
- If you have no handwriting yet, the plugin asks you to create one, and can open or download HandScript.
- Desktop only (Windows, Linux, macOS).

**Install:** unzip into `<your vault>/.obsidian/plugins/handscript-font/`, then enable
*HandScript Handwriting Font* in *Settings → Community plugins*.

## Updates

At startup HandScript checks GitHub for a newer release and offers to install it. You can also use
*Help → Check for updates*, or turn the startup check off there.

- **Built app:** the update is downloaded, HandScript closes, replaces its program files and starts again.
- **Running from source in a git clone:** the update runs `git pull` and reinstalls the dependencies.
- **Otherwise:** the download page opens.

**Your handwriting and settings are never lost.** They live in the data folder above, not in the
program folder, so updates don't touch them. Before every update, and the first time a new version
starts, HandScript also zips the data folder into `backups/` and keeps the last 10 backups. New versions
upgrade older data automatically. Settings they don't know yet are kept as they are.

*Coming from 1.0:* version 1.0 can't update itself yet, so install 1.1 once by hand (download it from
the Releases page, or `git pull` in your clone). Your handwriting is picked up automatically because it is
stored in the same data folder. Every update after that is automatic.

### Publishing a new version (for the maintainer)
1. Raise `__version__` in `handscript/__init__.py` and add a section to `CHANGELOG.md`.
2. Commit, then `git tag v1.2.0 && git push --tags`.
3. GitHub Actions builds both apps and publishes the release. Running copies see it at their next start.
