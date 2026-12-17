"""Persistent settings for Opens Raid Loot."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from app.paths import writable_root

# Next to the project / .exe (writable). Resolved at call time via property helpers.
def config_path() -> Path:
    return writable_root() / "config.json"


# Back-compat aliases used by docs/tests
PROJECT_ROOT = writable_root()
CONFIG_PATH = writable_root() / "config.json"


@dataclass
class AppConfig:
    eq_log_path: str = ""
    attendance_folder: str = ""
    discord_webhook: str = ""

    @property
    def webhook_configured(self) -> bool:
        return bool(self.discord_webhook.strip())


def load_config(path: Path | None = None) -> AppConfig:
    cfg_path = path or config_path()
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
    )


def save_config(config: AppConfig, path: Path | None = None) -> None:
    cfg_path = path or config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(asdict(config), indent=2) + "\n",
        encoding="utf-8",
    )
