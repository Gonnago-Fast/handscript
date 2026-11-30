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
            json.dump({"format": 1, **asdict(self)}, f, ensure_ascii=False)
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: str) -> "Profile":
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return cls(
            name=d.get("name", "My handwriting"),
            language=d.get("language", "English"),
            samples_per_char=d.get("samples_per_char", 3),
            glyphs={k: v for k, v in d.get("glyphs", {}).items() if v},
        )

    def has(self, ch: str) -> bool:
        return bool(self.glyphs.get(ch))


def list_profiles() -> list[str]:
    d = profiles_dir()
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json"))


@dataclass
class Settings:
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
    last_dir: str = ""

    @property
    def path(self) -> str:
        return os.path.join(data_dir(), "settings.json")

    def save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        try:
            with open(s.path, encoding="utf-8") as f:
                d = json.load(f)
            for k, v in d.items():
                if hasattr(s, k):
                    setattr(s, k, v)
        except (OSError, ValueError):
            pass
        return s
