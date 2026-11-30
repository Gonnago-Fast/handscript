"""Checks GitHub Releases for a newer version and installs it.

Only the program files are replaced. Handwriting profiles and settings live in the
per-user data folder (see profile.data_dir), which updates never touch; a backup
of that folder is made before every update anyway.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxyFactory, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from . import __version__
from .profile import backup_data

REPO = "Gonnago-Fast/handscript"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"


def parse_version(v: str) -> tuple:
    nums = [int(x) for x in re.findall(r"\d+", v or "")[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def install_kind() -> str:
    """frozen  = built app (HandScript.exe / HandScript binary)
    git     = running from a git checkout of the source
    manual  = anything else (we just open the download page)"""
    if getattr(sys, "frozen", False) and sys.platform in ("win32", "linux"):
        return "frozen"
    if os.path.isdir(os.path.join(project_root(), ".git")) and shutil.which("git"):
        return "git"
    return "manual"


def asset_for_platform(release: dict) -> dict | None:
    want = ("windows", ".zip") if sys.platform == "win32" else ("linux", ".tar.gz")
    for a in release.get("assets", []):
        n = a.get("name", "").lower()
        if want[0] in n and n.endswith(want[1]):
            return a
    return None


class Updater(QObject):
    """Usage: Updater(window, settings).check(silent=True)"""
    status = Signal(str)

    def __init__(self, window, settings):
        super().__init__(window)
        self.window = window
        self.settings = settings
        QNetworkProxyFactory.setUseSystemConfiguration(True)
        self.net = QNetworkAccessManager(self)
        self._reply = None

    # checking -------------------------------------------------------------------
    def check(self, silent: bool):
        req = QNetworkRequest(QUrl(API_LATEST))
        req.setRawHeader(b"Accept", b"application/vnd.github+json")
        req.setRawHeader(b"User-Agent", f"HandScript/{__version__}".encode())
        req.setTransferTimeout(15000)
        reply = self.net.get(req)
        reply.finished.connect(lambda: self._checked(reply, silent))

    def _checked(self, reply: QNetworkReply, silent: bool):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NoError:
            if not silent:
                QMessageBox.warning(self.window, "Update check failed",
                                    f"Couldn't reach GitHub:\n{reply.errorString()}")
            return
        try:
            rel = json.loads(bytes(reply.readAll()).decode("utf-8"))
        except ValueError:
            return
        tag = rel.get("tag_name", "")
        if not is_newer(tag):
            if not silent:
                QMessageBox.information(self.window, "No update",
                                        f"You have the newest version ({__version__}).")
            return
        if silent and tag == self.settings.skip_version:
            return
        self._offer(rel)

    def _offer(self, rel: dict):
        tag = rel.get("tag_name", "")
        notes = (rel.get("body") or "").strip().replace("**", "").replace("`", "")
        if len(notes) > 1200:
            notes = notes[:1200] + " …"
        box = QMessageBox(self.window)
        box.setWindowTitle("Update available")
        box.setIcon(QMessageBox.Information)
        box.setText(f"<b>HandScript {tag.lstrip('v')}</b> is available. You have {__version__}.")
        box.setInformativeText(
            "Your handwriting and settings are kept. A backup is made before updating."
            + (f"\n\nWhat's new:\n{notes}" if notes else ""))
        upd = box.addButton("Update now", QMessageBox.AcceptRole)
        box.addButton("Later", QMessageBox.RejectRole)
        skip = box.addButton("Skip this version", QMessageBox.DestructiveRole)
        box.setDefaultButton(upd)
        box.exec()
        if box.clickedButton() is skip:
            self.settings.skip_version = tag
            self.settings.save()
        elif box.clickedButton() is upd:
            self.install(rel)

    # installing -------------------------------------------------------------------
    def install(self, rel: dict):
        kind = install_kind()
        backup_data(f"before-update-to-{rel.get('tag_name', 'new')}")
        if kind == "frozen":
            asset = asset_for_platform(rel)
            if not asset:
                self._open_page("This release has no download for your system yet.")
                return
            self._download(asset)
        elif kind == "git":
            self._git_update(rel)
        else:
            self._open_page("Download the new version and replace the old program folder. "
                            "Your handwriting and settings are kept automatically.")

    def _open_page(self, msg):
        QMessageBox.information(self.window, "Update", msg)
        QDesktopServices.openUrl(QUrl(RELEASES_PAGE))

    def _download(self, asset: dict):
        self.tmp = tempfile.mkdtemp(prefix="handscript-update-")
        self.archive = os.path.join(self.tmp, asset["name"])
        self._file = open(self.archive, "wb")
        req = QNetworkRequest(QUrl(asset["browser_download_url"]))
        req.setRawHeader(b"User-Agent", f"HandScript/{__version__}".encode())
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,
                         QNetworkRequest.NoLessSafeRedirectPolicy)
        self.progress = QProgressDialog("Downloading update…", "Cancel", 0, 100, self.window)
        self.progress.setWindowTitle("Updating HandScript")
        self.progress.setWindowModality(Qt.WindowModal)
        self.progress.setMinimumDuration(0)
        reply = self.net.get(req)
        self._reply = reply
        reply.readyRead.connect(lambda: self._file.write(bytes(reply.readAll())))
        reply.downloadProgress.connect(self._progress)
        reply.finished.connect(self._downloaded)
        self.progress.canceled.connect(reply.abort)

    def _progress(self, got, total):
        if total > 0:
            self.progress.setValue(int(got * 100 / total))

    def _downloaded(self):
        reply = self._reply
        self._file.write(bytes(reply.readAll()))
        self._file.close()
        self.progress.close()
        reply.deleteLater()
        if reply.error() != QNetworkReply.NoError:
            shutil.rmtree(self.tmp, ignore_errors=True)
            if reply.error() != QNetworkReply.OperationCanceledError:
                QMessageBox.warning(self.window, "Update failed", reply.errorString())
            return
        try:
            new_dir = self._extract()
            self._swap_and_restart(new_dir)
        except Exception as e:  # never leave the user with a broken install
            shutil.rmtree(self.tmp, ignore_errors=True)
            QMessageBox.warning(self.window, "Update failed",
                                f"{e}\n\nNothing was changed. You can download the update manually.")
            QDesktopServices.openUrl(QUrl(RELEASES_PAGE))

    def _extract(self) -> str:
        out = os.path.join(self.tmp, "new")
        if self.archive.endswith(".zip"):
            with zipfile.ZipFile(self.archive) as z:
                z.extractall(out)
        else:
            with tarfile.open(self.archive) as t:
                try:
                    t.extractall(out, filter="data")
                except TypeError:
                    t.extractall(out)
        exe = "HandScript.exe" if sys.platform == "win32" else "HandScript"
        for root, _, files in os.walk(out):
            if exe in files:
                return root
        raise RuntimeError("The downloaded update doesn't contain the program.")

    def _swap_and_restart(self, new_dir: str):
        dest = os.path.dirname(sys.executable)
        exe_name = os.path.basename(sys.executable)
        pid = os.getpid()
        if sys.platform == "win32":
            # PowerShell instead of a .bat: Wait-Process waits for this exact process (the old
            # tasklist|find check hung when started without a console) and handles any path.
            script = os.path.join(tempfile.gettempdir(), f"handscript-update-{pid}.ps1")
            log = os.path.join(tempfile.gettempdir(), "handscript-update.log")
            def q(x):
                return "'" + x.replace("'", "''") + "'"
            body = f"""$ErrorActionPreference = 'Stop'
$dest = {q(dest)}; $new = {q(new_dir)}; $tmp = {q(self.tmp)}; $exe = Join-Path $dest {q(exe_name)}
Start-Transcript -Path {q(log)} -Force | Out-Null
try {{
  Wait-Process -Id {pid} -Timeout 120 -ErrorAction SilentlyContinue
  Start-Sleep -Milliseconds 500
  $ok = $false
  for ($i = 0; $i -lt 20 -and -not $ok; $i++) {{
    try {{
      if ((Test-Path $exe) -and (Test-Path (Join-Path $dest '_internal'))) {{
        Remove-Item -Recurse -Force (Join-Path $dest '_internal')
      }}
      Copy-Item -Path (Join-Path $new '*') -Destination $dest -Recurse -Force
      $ok = $true
    }} catch {{ Start-Sleep -Seconds 1 }}
  }}
  if (-not $ok) {{ throw 'Could not copy the new files' }}
  Start-Process -FilePath $exe
  Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}} catch {{
  Add-Type -AssemblyName PresentationFramework
  [System.Windows.MessageBox]::Show("The HandScript update failed: $_`nPlease download it from {RELEASES_PAGE}", 'HandScript') | Out-Null
}}
Stop-Transcript | Out-Null
Remove-Item -Force $MyInvocation.MyCommand.Path -ErrorAction SilentlyContinue
"""
            with open(script, "w", encoding="utf-8-sig") as f:   # BOM: PowerShell 5 reads it as UTF-8
                f.write(body)
            CREATE_NO_WINDOW = 0x08000000
            subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                              "-WindowStyle", "Hidden", "-File", script],
                             creationflags=CREATE_NO_WINDOW | 0x00000200, close_fds=True)
        else:
            script = os.path.join(self.tmp, "update.sh")
            with open(script, "w", encoding="utf-8") as f:
                f.write(f"""#!/bin/sh
while kill -0 {pid} 2>/dev/null; do sleep 0.5; done
if [ -x "{dest}/{exe_name}" ] && [ -d "{dest}/_internal" ]; then rm -rf "{dest}/_internal"; fi
cp -a "{new_dir}/." "{dest}/" || exit 1
chmod +x "{dest}/{exe_name}"
nohup "{dest}/{exe_name}" >/dev/null 2>&1 &
rm -rf "{self.tmp}"
""")
            subprocess.Popen(["sh", script], start_new_session=True, close_fds=True)
        QMessageBox.information(self.window, "Updating",
                                "HandScript will now close, update itself and start again.")
        self.window.close()
        QTimer.singleShot(0, QApplication.quit)

    def _git_update(self, rel: dict):
        root = project_root()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = subprocess.run(["git", "-C", root, "pull", "--ff-only"], capture_output=True, text=True)
            if r.returncode == 0:
                subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r",
                                os.path.join(root, "requirements.txt")], capture_output=True)
        finally:
            QApplication.restoreOverrideCursor()
        if r.returncode != 0:
            QMessageBox.warning(self.window, "Update failed",
                                "git pull failed (do you have local changes?):\n\n" + (r.stderr or r.stdout))
            return
        if QMessageBox.question(self.window, "Updated",
                                "The update was installed. Restart HandScript now?") == QMessageBox.Yes:
            QProcess.startDetached(sys.executable, [os.path.abspath(sys.argv[0])] + sys.argv[1:])
            self.window.close()
            QTimer.singleShot(0, QApplication.quit)
