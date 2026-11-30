"""Keeps a ready-to-use "Handwriting" font of the current profile in the data folder.

Other programs (like the HandScript Obsidian plugin) read it from
    <data folder>/fonts/Handwriting.ttf   and   <data folder>/fonts/info.json
and find the app itself through <data folder>/app.json.
"""
from __future__ import annotations

import json
import os
import sys
import time

from . import __version__
from .profile import Profile, data_dir

FAMILY = "Handwriting"


def fonts_dir() -> str:
    d = os.path.join(data_dir(), "fonts")
    os.makedirs(d, exist_ok=True)
    return d


def shared_font_path() -> str:
    return os.path.join(fonts_dir(), "Handwriting.ttf")


def _info_path() -> str:
    return os.path.join(fonts_dir(), "info.json")


def is_current(profile: Profile) -> bool:
    try:
        with open(_info_path(), encoding="utf-8") as f:
            info = json.load(f)
        return (os.path.exists(shared_font_path())
                and info.get("profile_file") == profile.path
                and info.get("profile_mtime") == os.path.getmtime(profile.path)
                and info.get("app_version") == __version__)
    except (OSError, ValueError):
        return False


def export_shared_font(profile: Profile, settings=None, force=False) -> str | None:
    """(Re)build fonts/Handwriting.ttf if the profile changed. Returns the path or None."""
    from .fontgen import build_font
    if not profile.glyphs:
        return None
    if not force and is_current(profile):
        return shared_font_path()
    path = shared_font_path()
    tmp = path + ".tmp"
    kw = {}
    if settings is not None:
        kw = dict(pen_width=settings.pen_width, letter_spacing=settings.letter_spacing,
                  word_spacing=settings.word_spacing)
    build_font(profile, tmp, family=FAMILY, **kw)
    for _ in range(10):  # another program may be reading the old file for a moment
        try:
            os.replace(tmp, path)
            break
        except PermissionError:
            time.sleep(0.2)
    else:
        return None
    info = {"family": FAMILY, "profile": profile.name, "profile_file": profile.path,
            "profile_mtime": os.path.getmtime(profile.path) if os.path.exists(profile.path) else 0,
            "app_version": __version__, "updated": time.time(), "characters": len(profile.glyphs)}
    with open(_info_path(), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    return path


def write_app_location():
    """Tell other programs where this app is, so they can start it or ask it for the font."""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable]
    else:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        py = sys.executable
        if sys.platform == "win32" and py.lower().endswith("python.exe"):
            pyw = py[:-10] + "pythonw.exe"
            py = pyw if os.path.exists(pyw) else py
        cmd = [py, os.path.join(root, "run.py")]
    try:
        with open(os.path.join(data_dir(), "app.json"), "w", encoding="utf-8") as f:
            json.dump({"version": __version__, "command": cmd, "platform": sys.platform}, f, indent=2)
    except OSError:
        pass
