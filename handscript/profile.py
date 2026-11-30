"""Handwriting profile: the samples the user wrote for each character, plus app settings.

Coordinate system of a stored sample (one "unit" = height of a capital letter):
    baseline  y = 0
    x-height  y = -0.55
    cap/asc.  y = -1.0
    descender y = +0.45
x grows to the right; the sample's absolute x position does not matter (it is
normalised when rendering). Each stroke is a list of [x, y, pressure].
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field, asdict

from PySide6.QtCore import QStandardPaths

X_HEIGHT = -0.55
CAP = -1.0
DESC = 0.45


def data_dir() -> str:
    base = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".handscript")
    os.makedirs(os.path.join(base, "profiles"), exist_ok=True)
    return base


def profiles_dir() -> str:
    return os.path.join(data_dir(), "profiles")


def _slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")
    return s or "profile"


@dataclass
class Profile:
    name: str = "My handwriting"
    language: str = "English"
    samples_per_char: int = 3
    glyphs: dict = field(default_factory=dict)  # char -> list[sample]; sample = list[stroke]

    @property
    def path(self) -> str:
        return os.path.join(profiles_dir(), _slug(self.name) + ".json")

    def save(self, path: str | None = None):
        path = path or self.path
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({**getattr(self, "_extra", {}), "format": 1, **asdict(self)}, f, ensure_ascii=False)
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: str) -> "Profile":
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        p = cls(
            name=d.get("name", "My handwriting"),
            language=d.get("language", "English"),
            samples_per_char=d.get("samples_per_char", 3),
            glyphs={k: v for k, v in d.get("glyphs", {}).items() if v},
        )
        known = {"format", "name", "language", "samples_per_char", "glyphs"}
        p._extra = {k: v for k, v in d.items() if k not in known}  # keep fields from newer versions
        return p

    def has(self, ch: str) -> bool:
        return bool(self.glyphs.get(ch))


def list_profiles() -> list[str]:
    d = profiles_dir()
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json"))


@dataclass
class Settings:
    _extra = {}

    profile_path: str = ""
    size_pt: float = 13.0          # capital-letter height in points
    line_spacing: float = 2.1      # in capital-letter heights
    letter_spacing: float = 0.08   # extra space between letters (units)
    word_spacing: float = 0.42     # width of a space (units)
    pen_width: float = 0.085       # stroke width (units)
    ink: str = "#1a2a6c"
    paper: str = "lined"           # blank | lined | grid
    page_size: str = "A4"          # A4 | Letter
    margin_mm: float = 20.0
    variation: float = 0.5         # 0 = perfectly regular, 1 = messy
    seed: int = 1
    use_pressure: bool = True
    align_to_lines: bool = True    # snap handwriting onto the paper lines
    last_dir: str = ""
    check_updates: bool = True
    skip_version: str = ""         # release the user chose to skip
    last_version: str = ""         # app version that last used this data
    data_format: int = 1

    @property
    def path(self) -> str:
        return os.path.join(data_dir(), "settings.json")

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({**self._extra, **asdict(self)}, f, indent=2)
        os.replace(tmp, self.path)

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        s._extra = {}
        try:
            with open(s.path, encoding="utf-8") as f:
                d = json.load(f)
            defaults = asdict(cls())
            for k, v in d.items():
                if k in defaults and (v is None or isinstance(v, type(defaults[k]))
                                      or (isinstance(defaults[k], float) and isinstance(v, int))):
                    setattr(s, k, v)
                elif k not in defaults:
                    s._extra[k] = v   # keep settings written by a newer version
        except (OSError, ValueError):
            pass
        return s


# --- keeping user data safe across updates -------------------------------------
#
# Everything the user creates (handwriting profiles, settings, the draft text) lives
# in the per-user data folder, never next to the program. Updates only replace the
# program files, so the data survives. On top of that:
#   * the data folder is zipped into backups/ before every update and whenever a
#     different app version starts for the first time (last 10 backups are kept);
#   * migrate_data() upgrades old data formats in place, step by step;
#   * unknown settings written by newer versions are kept, not deleted.

DATA_FORMAT = 1
_KEEP_BACKUPS = 10


def backup_data(reason: str) -> str | None:
    import time
    import zipfile
    base = data_dir()
    bdir = os.path.join(base, "backups")
    os.makedirs(bdir, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S") + "-" + _slug(reason) + ".zip"
    path = os.path.join(bdir, name)
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for root, dirs, files in os.walk(base):
                dirs[:] = [d for d in dirs if d != "backups"]
                for f in files:
                    full = os.path.join(root, f)
                    z.write(full, os.path.relpath(full, base))
    except OSError:
        return None
    old = sorted(f for f in os.listdir(bdir) if f.endswith(".zip"))
    for f in old[:-_KEEP_BACKUPS]:
        try:
            os.remove(os.path.join(bdir, f))
        except OSError:
            pass
    return path


def migrate_data(settings: "Settings", app_version: str):
    """Run once per new app version: back up, then upgrade data formats."""
    if settings.last_version == app_version and settings.data_format >= DATA_FORMAT:
        return
    has_data = bool(list_profiles()) or os.path.exists(settings.path)
    if has_data:
        backup_data(f"before-v{app_version}")
    # future format upgrades go here, e.g.:
    # if settings.data_format < 2: ...; settings.data_format = 2
    settings.data_format = max(settings.data_format, DATA_FORMAT)
    settings.last_version = app_version
    settings.save()
