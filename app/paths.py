"""Resolve paths for source runs and frozen (PyInstaller) builds."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "Opens Raid Loot"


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
    """Directory for config.json.

    Frozen (installed) builds use ``%APPDATA%\\Opens Raid Loot`` because the
    install folder is replaced on every update. Source runs use the project root.
    """
    if is_frozen():
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    return Path(__file__).resolve().parents[1]


def legacy_config_path() -> Path | None:
    """Where the old portable .exe kept config.json (next to the exe)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent / "config.json"
    return None
