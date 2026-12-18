"""Upload extracted raid files to Discord via webhook."""

from __future__ import annotations

import io
import re
import time
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Callable

import requests

from app.core.log_parser import parse_timestamp
from app.core.textio import read_text_fallback

BOT_USERNAME = "LootLogBot"
DEFAULT_PAUSE_SECONDS = 0.6
MAX_RATE_LIMIT_RETRIES = 3
# Any single file bigger than this is zipped before it is sent.
ZIP_THRESHOLD_BYTES = int(4.5 * 1024 * 1024)
# Discord's webhook attachment limit (conservative); checked after zipping.
MAX_FILE_BYTES = 10 * 1024 * 1024
TEXT_CONTENT_TYPE = "text/plain; charset=utf-8"
ZIP_CONTENT_TYPE = "application/zip"
ProgressCallback = Callable[[float, str], None]

_WEBHOOK_RE = re.compile(
    r"^https://(?:(?:ptb|canary)\.)?(?:discord|discordapp)\.com/api/(?:v\d+/)?webhooks/\S+$",
    re.IGNORECASE,
)


def looks_like_discord_webhook(url: str) -> bool:
    """Loose format check for a Discord webhook URL (does not contact Discord)."""
    return _WEBHOOK_RE.match((url or "").strip()) is not None


@dataclass
class UploadItem:
    """One Discord message: a caption plus a single attachment.

    ``content`` is the readable text. ``data`` is what is actually sent (the
    UTF-8 text, or a zip of it when the file is large); it defaults to the
    UTF-8 encoding of ``content``.
    """

    filename: str
    content: str
    caption: str
    data: bytes = b""
    content_type: str = TEXT_CONTENT_TYPE

    def __post_init__(self) -> None:
        if not self.data:
            self.data = self.content.encode("utf-8")


def make_upload_item(filename: str, text: str, caption: str) -> UploadItem:
    """Build an item, zipping it when the text is over ``ZIP_THRESHOLD_BYTES``."""
    raw = text.encode("utf-8")
    if len(raw) <= ZIP_THRESHOLD_BYTES:
        return UploadItem(filename=filename, content=text, caption=caption, data=raw)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(filename, raw)
    zip_name = f"{Path(filename).stem}.zip"
    return UploadItem(
        filename=zip_name,
        content=text,
        caption=f"{caption} (zipped)",
        data=buffer.getvalue(),
        content_type=ZIP_CONTENT_TYPE,
    )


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
            make_upload_item(
                f"RaidLogs({day}).txt",
                "\n".join(combined) + "\n",
                f"Raid chat and loot log for {day}",
            )
        )

    for path in roster_paths:
        path = Path(path)
        try:
            text = read_text_fallback(path)
        except OSError as exc:
            raise OSError(f"Could not read roster file {path.name}: {exc}") from exc
        items.append(
            make_upload_item(
                path.name,
                text if text.endswith("\n") else text + "\n",
                f"Attendance roster: {path.name}",
            )
        )

    return items


def _post_item(http, url: str, payload: dict, item: UploadItem):
    # A fresh file object each time: a retry must not reuse an already-read stream.
    files = {"file": (item.filename, io.BytesIO(item.data), item.content_type)}
    return http.post(url, data=payload, files=files, timeout=60)


def _retry_delay(response) -> float:
    """Seconds to wait after an HTTP 429, using Discord's ``retry_after``."""
    retry_after = 1.0
    try:
        retry_after = float(response.json().get("retry_after", retry_after))
    except (ValueError, TypeError, AttributeError, requests.JSONDecodeError):
        pass
    return min(max(retry_after, 0.5), 30.0)


def upload_items(
    webhook_url: str,
    items: list[UploadItem],
    *,
    pause_seconds: float = DEFAULT_PAUSE_SECONDS,
    progress: ProgressCallback | None = None,
    session: requests.Session | None = None,
) -> UploadResult:
    """Post each item as its own webhook message with its attachment."""
    url = (webhook_url or "").strip()
    if not url:
        return UploadResult(ok=False, message="Discord webhook is not set.", uploaded=[])
    if not items:
        return UploadResult(ok=False, message="Nothing to upload.", uploaded=[])

    # Check sizes up front so nothing is sent if a file can never be accepted.
    for item in items:
        if len(item.data) > MAX_FILE_BYTES:
            size_mb = len(item.data) / (1024 * 1024)
            limit_mb = MAX_FILE_BYTES / (1024 * 1024)
            return UploadResult(
                ok=False,
                message=(
                    f"{item.filename} is {size_mb:.1f} MB, over Discord's "
                    f"{limit_mb:.0f} MB file limit. Nothing was sent."
                ),
                uploaded=[],
            )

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
            response = _post_item(http, url, payload, item)
            for _ in range(MAX_RATE_LIMIT_RETRIES):
                if response.status_code != 429:
                    break
                time.sleep(_retry_delay(response))
                response = _post_item(http, url, payload, item)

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
