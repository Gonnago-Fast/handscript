#!/usr/bin/env bash
# Builds dist/HandScript/HandScript and installs a menu entry for the current user.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --name HandScript \
  --collect-data docx --hidden-import PySide6.QtSvg --hidden-import PySide6.QtNetwork --collect-submodules cv2 run.py
APP="$(pwd)/dist/HandScript/HandScript"
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/handscript.desktop <<DESK
[Desktop Entry]
Type=Application
Name=HandScript
Comment=Type in your own handwriting
Exec=$APP
Terminal=false
Categories=Office;Graphics;
DESK
echo "Done! Start $APP (or find HandScript in your app menu)."
