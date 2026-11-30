# Changelog

## 1.2.2
- The "Handwriting" font has a normal size even if you wrote your letters small (or large) in the boxes: glyphs are scaled so small letters reach the x-height and capitals the cap height.
- Obsidian plugin: the font now also works in Obsidian windows other than the main one (Settings, pop-out windows).

## 1.2.1
- Fixed: updating on Windows got stuck (the update script waited forever). Updates now run through a hidden PowerShell script that waits for HandScript to close, copies the new version and restarts it. If something goes wrong, it shows a message (log: %TEMP%\handscript-update.log).
- The update window no longer shows Markdown symbols in "What's new".

## 1.2.0
- **Handwriting from a photo:** if you can't write on your computer, print a template (Handwriting → Import from a photo of my handwriting, or the button in the first-start window), fill it in with a pen, then photograph or scan it. HandScript finds the page, straightens it, and turns your ink into pen strokes.
- **Obsidian plugin** (`handscript-obsidian-plugin.zip`): adds your handwriting as a "Handwriting" font to Obsidian's font selection and keeps it up to date. Desktop only.
- HandScript now keeps a ready-made "Handwriting" font of your current handwriting in its data folder for other programs. Command line: `HandScript --export-font [file.ttf]`.
- Exported fonts sit on the baseline like the text in the app.

## 1.1.0
- **Align to lines:** every letter is placed exactly on the baseline (also if you wrote it a bit too high or low during setup), and every line of text sits on a line of the paper. Works on lined, ruled and grid paper.
- New paper types: lined 8 mm (DIN Lineatur 27), US college ruled (7.1 mm), US wide ruled (8.7 mm), 5 mm grid. Button to fit the letter size to the lines.
- **Automatic updates:** HandScript checks for a new version at startup and can install it with one click (Help → Check for updates).
- Your handwriting and settings are always kept when updating. A backup is made before every update (Help → Open data folder → backups).

## 1.0.0
- First version.
