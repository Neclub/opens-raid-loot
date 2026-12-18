"""Small shared text-file helpers."""

from __future__ import annotations

from pathlib import Path


def read_text_fallback(path: Path | str) -> str:
    """Read a text file as UTF-8, falling back to Windows-1252 if needed."""
    path = Path(path)
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="windows-1252", errors="replace")
