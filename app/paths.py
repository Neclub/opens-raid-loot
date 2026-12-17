"""Resolve paths for source runs and frozen (PyInstaller) builds."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def resource_root() -> Path:
    """Bundled read-only assets (theme, icon, etc.).

    Source layout: ``<project>/app/gui/...``
    Frozen layout: ``_MEIPASS/gui/...`` (also accepts legacy ``_MEIPASS/app/gui/...``).
    """
    if is_frozen():
        meipass = Path(sys._MEIPASS)  # type: ignore[attr-defined]
        for candidate in (meipass, meipass / "app"):
            if (candidate / "gui" / "theme.qss").is_file():
                return candidate
        return meipass
    return Path(__file__).resolve().parent


def writable_root() -> Path:
    """Directory for config.json — next to the .exe when frozen."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]
