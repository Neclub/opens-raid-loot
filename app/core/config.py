"""Persistent settings for Opens Raid Loot."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.paths import legacy_config_path, writable_root


# Project root for source runs, %APPDATA%\Opens Raid Loot when installed.
def config_path() -> Path:
    return writable_root() / "config.json"


def migrate_legacy_config(new_path: Path, legacy_path: Path | None) -> bool:
    """Copy an old portable config.json to ``new_path`` if there is none yet."""
    if legacy_path is None or new_path.exists() or not legacy_path.is_file():
        return False
    try:
        new_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy_path, new_path)
    except OSError:
        return False
    return True


@dataclass
class AppConfig:
    eq_log_path: str = ""
    attendance_folder: str = ""
    discord_webhook: str = ""
    # Window layout (optional; empty means "use defaults").
    window_geometry: str = ""  # base64 text from QWidget.saveGeometry()
    splitter_sizes: list[int] = field(default_factory=list)

    @property
    def webhook_configured(self) -> bool:
        return bool(self.discord_webhook.strip())


def _clean_sizes(value: object) -> list[int]:
    if not isinstance(value, list):
        return []
    sizes: list[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int) or item < 0:
            return []
        sizes.append(item)
    return sizes


def load_config(path: Path | None = None) -> AppConfig:
    cfg_path = path or config_path()
    if path is None:
        migrate_legacy_config(cfg_path, legacy_config_path())
    if not cfg_path.is_file():
        return AppConfig()
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return AppConfig()
    if not isinstance(data, dict):
        return AppConfig()
    return AppConfig(
        eq_log_path=str(data.get("eq_log_path", "") or ""),
        attendance_folder=str(data.get("attendance_folder", "") or ""),
        discord_webhook=str(data.get("discord_webhook", "") or ""),
        window_geometry=str(data.get("window_geometry", "") or ""),
        splitter_sizes=_clean_sizes(data.get("splitter_sizes")),
    )


def save_config(config: AppConfig, path: Path | None = None) -> None:
    cfg_path = path or config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(asdict(config), indent=2) + "\n",
        encoding="utf-8",
    )
