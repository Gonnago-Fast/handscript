@echo off
REM Builds dist\HandScript\HandScript.exe  (needs Python 3.10+ from python.org)
cd /d "%~dp0"
python -m venv .venv || goto :err
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller || goto :err
pyinstaller --noconfirm --clean --windowed --name HandScript ^
  --collect-data docx --hidden-import PySide6.QtSvg --hidden-import PySide6.QtNetwork --collect-submodules cv2 run.py || goto :err
echo.
echo Done! Start dist\HandScript\HandScript.exe
pause
exit /b 0
:err
echo Build failed.
pause
exit /b 1
