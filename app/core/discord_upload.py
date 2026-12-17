"""Upload extracted raid files to Discord via webhook."""

from __future__ import annotations

import io
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Callable

import requests

from app.core.log_parser import parse_timestamp

BOT_USERNAME = "LootLogBot"
DEFAULT_PAUSE_SECONDS = 0.6
ProgressCallback = Callable[[float, str], None]


@dataclass
class UploadItem:
    filename: str
    content: str
    caption: str


@dataclass
class UploadResult:
    ok: bool
    message: str
    uploaded: list[str]


def merge_raid_and_loot_chronological(
    raid_lines: list[str],
    loot_lines: list[str],
) -> list[str]:
    """Merge raid chat and loot lines in chronological order.

    Both input lists are already time-ordered from the log scan, so this is a
    linear two-pointer merge (no full re-sort).
    """
    if not loot_lines:
        return list(raid_lines)
    if not raid_lines:
        return list(loot_lines)

    merged: list[str] = []
    i = j = 0
    while i < len(raid_lines) and j < len(loot_lines):
        raid_ts = parse_timestamp(raid_lines[i]) or datetime.min
        loot_ts = parse_timestamp(loot_lines[j]) or datetime.min
        if raid_ts <= loot_ts:
            merged.append(raid_lines[i])
            i += 1
        else:
            merged.append(loot_lines[j])
            j += 1
    if i < len(raid_lines):
        merged.extend(raid_lines[i:])
    if j < len(loot_lines):
        merged.extend(loot_lines[j:])
    return merged


def build_upload_items(
    target: date,
    raid_lines: list[str],
    loot_lines: list[str],
    roster_paths: list[Path],
) -> list[UploadItem]:
    """Build the Discord file list: combined raid/loot log, then rosters."""
    day = target.isoformat()
    items: list[UploadItem] = []

    combined = merge_raid_and_loot_chronological(raid_lines, loot_lines)
    if combined:
        items.append(
            UploadItem(
                filename=f"RaidLogs({day}).txt",
                content="\n".join(combined) + "\n",
                caption=f"Raid chat and loot log for {day}",
            )
        )

    for path in roster_paths:
        path = Path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="windows-1252", errors="replace")
        except OSError as exc:
            raise OSError(f"Could not read roster file {path.name}: {exc}") from exc
        items.append(
            UploadItem(
                filename=path.name,
                content=text if text.endswith("\n") else text + "\n",
                caption=f"Attendance roster: {path.name}",
            )
        )

    return items


def upload_items(
    webhook_url: str,
    items: list[UploadItem],
    *,
    pause_seconds: float = DEFAULT_PAUSE_SECONDS,
    progress: ProgressCallback | None = None,
    session: requests.Session | None = None,
) -> UploadResult:
    """Post each item as its own webhook message with a .txt attachment."""
    url = (webhook_url or "").strip()
    if not url:
        return UploadResult(ok=False, message="Discord webhook is not set.", uploaded=[])
    if not items:
        return UploadResult(ok=False, message="Nothing to upload.", uploaded=[])

    own_session = session is None
    http = session or requests.Session()
    uploaded: list[str] = []

    try:
        total = len(items)
        for index, item in enumerate(items, start=1):
            if progress:
                progress((index - 1) / total, f"Uploading {item.filename}…")

            payload = {
                "content": item.caption,
                "username": BOT_USERNAME,
            }
            file_bytes = item.content.encode("utf-8")
            files = {
                "file": (item.filename, io.BytesIO(file_bytes), "text/plain; charset=utf-8"),
            }
            response = http.post(url, data=payload, files=files, timeout=60)
            if response.status_code == 429:
                retry_after = 1.0
                try:
                    retry_after = float(response.json().get("retry_after", retry_after))
                except (ValueError, TypeError, requests.JSONDecodeError):
                    pass
                time.sleep(max(retry_after, 0.5))
                response = http.post(url, data=payload, files=files, timeout=60)

            if response.status_code not in (200, 204):
                detail = response.text.strip()[:300] or response.reason
                return UploadResult(
                    ok=False,
                    message=f"Discord rejected {item.filename} (HTTP {response.status_code}): {detail}",
                    uploaded=uploaded,
                )

            uploaded.append(item.filename)
            if index < total and pause_seconds > 0:
                time.sleep(pause_seconds)

        if progress:
            progress(1.0, "Upload complete")
        return UploadResult(
            ok=True,
            message=f"Sent {len(uploaded)} file(s) to Discord.",
            uploaded=uploaded,
        )
    except requests.RequestException as exc:
        return UploadResult(
            ok=False,
            message=f"Upload failed: {exc}",
            uploaded=uploaded,
        )
    finally:
        if own_session:
            http.close()
