"""Streaming EverQuest log parser for one calendar day.

Uses binary search seeks to bound the selected day, then streams only that
byte range so multi-gigabyte logs are never loaded into memory.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import BinaryIO, Callable, Iterable

# [Wed Dec 16 20:27:34 2026]
TIMESTAMP_RE = re.compile(
    r"^\[(?P<dow>\w{3})\s+"
    r"(?P<mon>\w{3})\s+"
    r"(?P<day>\d{1,2})\s+"
    r"(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2})\s+"
    r"(?P<year>\d{4})\]"
)

# Fast ASCII path: "[Wed Dec 16 20:27:34 2026]" — day may be 1 or 2 digits.
_FAST_TS_RE = re.compile(
    br"^\[\w{3} (?P<mon>\w{3}) +(?P<day>\d{1,2}) "
    br"(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2}) (?P<year>\d{4})\]"
)

MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}

MONTHS_BYTES = {k.encode("ascii"): v for k, v in MONTHS.items()}

# Single pass over the lowered line instead of four separate substring checks.
RAID_CHAT_RE = re.compile(
    r"tells? (?:the|your) raid,",
    re.IGNORECASE,
)

# Cheap byte needles — EQ logs are overwhelmingly ASCII.
_RAID_NEEDLE = b"raid,"
_LOOT_NEEDLE = b"looted"

CHUNK_SIZE = 4 * 1024 * 1024  # 4 MB — fewer syscalls on large day slices
PROGRESS_STEP = 0.02  # emit at most every 2% while scanning
ProgressCallback = Callable[[float, str], None]


@dataclass
class ScanResult:
    raid_lines: list[str] = field(default_factory=list)
    loot_lines: list[str] = field(default_factory=list)
    raid_start: datetime | None = None
    raid_end: datetime | None = None
    day_start_offset: int = 0
    day_end_offset: int = 0
    bytes_scanned: int = 0
    message: str = ""


def decode_line(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("windows-1252", errors="replace")


def _datetime_from_parts(
    mon: int | None,
    day: int,
    hour: int,
    minute: int,
    second: int,
    year: int,
) -> datetime | None:
    if mon is None:
        return None
    try:
        return datetime(year, mon, day, hour, minute, second)
    except ValueError:
        return None


def parse_timestamp_bytes(line: bytes) -> datetime | None:
    """Parse an EQ timestamp from raw bytes (avoids decode during seeks/filters)."""
    match = _FAST_TS_RE.match(line)
    if not match:
        return None
    return _datetime_from_parts(
        MONTHS_BYTES.get(match.group("mon")),
        int(match.group("day")),
        int(match.group("h")),
        int(match.group("m")),
        int(match.group("s")),
        int(match.group("year")),
    )


def parse_timestamp(line: str) -> datetime | None:
    match = TIMESTAMP_RE.match(line)
    if not match:
        return None
    return _datetime_from_parts(
        MONTHS.get(match.group("mon")),
        int(match.group("day")),
        int(match.group("h")),
        int(match.group("m")),
        int(match.group("s")),
        int(match.group("year")),
    )


def is_raid_chat_line(line: str) -> bool:
    return RAID_CHAT_RE.search(line) is not None


def is_loot_line(line: str) -> bool:
    return "looted" in line.lower()


def _line_may_matter(raw: bytes) -> bool:
    """Byte prefilter — skip combat spam before decode."""
    lower = raw.lower()
    return _RAID_NEEDLE in lower or _LOOT_NEEDLE in lower


def _line_date(line_bytes: bytes) -> date | None:
    if not line_bytes:
        return None
    ts = parse_timestamp_bytes(line_bytes)
    if ts is None:
        # Rare non-ASCII / odd spacing — fall back via decode.
        ts = parse_timestamp(decode_line(line_bytes))
    return ts.date() if ts else None


def _sync_line_start(fh: BinaryIO, offset: int, file_size: int) -> int:
    """Return the byte offset of the start of the line that contains ``offset``."""
    if offset <= 0:
        return 0
    if offset >= file_size:
        offset = file_size - 1

    back = min(offset, 65536)
    start = offset - back
    fh.seek(start)
    blob = fh.read(back)
    nl = blob.rfind(b"\n")
    if nl == -1:
        return start
    return start + nl + 1


def _read_dated_line(
    fh: BinaryIO, offset: int, file_size: int
) -> tuple[int, bytes, date | None]:
    """Read the line containing ``offset``, then skip forward if undated."""
    if file_size <= 0:
        return 0, b"", None

    line_start = _sync_line_start(fh, offset, file_size)
    fh.seek(line_start)

    for _ in range(64):
        pos = fh.tell()
        if pos >= file_size:
            break
        raw = fh.readline()
        if not raw:
            break
        line = raw.rstrip(b"\r\n")
        line_d = _line_date(line)
        if line_d is not None:
            return pos, line, line_d

    probe = line_start
    for _ in range(64):
        if probe <= 0:
            break
        probe = _sync_line_start(fh, max(0, probe - 2), file_size)
        fh.seek(probe)
        raw = fh.readline()
        line = raw.rstrip(b"\r\n")
        line_d = _line_date(line)
        if line_d is not None:
            return probe, line, line_d
        if probe == 0:
            break
        probe = max(0, probe - 1)

    return line_start, b"", None


def find_day_bounds(path: Path | str, target: date) -> tuple[int, int]:
    """Return [start, end) byte offsets for lines belonging to ``target``.

    ``end`` is the first byte of the next calendar day, or EOF if the log
    ends on ``target``.
    """
    path = Path(path)
    file_size = path.stat().st_size
    if file_size == 0:
        return 0, 0

    with path.open("rb") as fh:
        _, _, first_date = _read_dated_line(fh, 0, file_size)
        _, _, last_date = _read_dated_line(fh, max(0, file_size - 1), file_size)

        if first_date is None and last_date is None:
            return 0, 0
        if first_date is not None and target < first_date:
            return 0, 0
        if last_date is not None and target > last_date:
            return 0, 0

        day_start = _lower_bound_date(fh, file_size, target)
        if day_start is None:
            return 0, 0

        next_day = target + timedelta(days=1)
        if last_date is not None and last_date < next_day:
            day_end = file_size
        else:
            day_end = _lower_bound_date(fh, file_size, next_day)
            if day_end is None:
                day_end = file_size

        if day_end < day_start:
            day_end = day_start
        return day_start, day_end


def _lower_bound_date(fh: BinaryIO, file_size: int, target: date) -> int | None:
    """Lowest line-start offset whose timestamp date is >= ``target``."""
    lo = 0
    hi = file_size
    answer: int | None = None

    while lo < hi:
        mid = (lo + hi) // 2
        line_start, _line, line_d = _read_dated_line(fh, mid, file_size)

        if line_d is None:
            if mid + 1 >= hi:
                break
            lo = mid + 1
            continue

        if line_d >= target:
            answer = line_start
            hi = mid
        else:
            fh.seek(line_start)
            fh.readline()
            new_lo = fh.tell()
            if new_lo <= lo:
                new_lo = mid + 1
            lo = new_lo

    return answer


def iter_day_raw_lines(
    path: Path | str,
    start: int,
    end: int,
    progress: ProgressCallback | None = None,
) -> Iterable[bytes]:
    """Yield raw line bytes (no newline) for [start, end)."""
    path = Path(path)
    if end <= start:
        return

    total = max(1, end - start)
    leftover = b""
    scanned = 0
    last_pct = -1.0

    with path.open("rb") as fh:
        fh.seek(start)
        while True:
            at = fh.tell()
            if at >= end and not leftover:
                break

            remaining = max(0, end - at)
            chunk = fh.read(min(CHUNK_SIZE, remaining)) if remaining else b""
            scanned += len(chunk)
            data = leftover + chunk
            if not data:
                break

            if chunk and at + len(chunk) < end:
                parts = data.split(b"\n")
                leftover = parts.pop()
            else:
                parts = data.split(b"\n")
                leftover = b""

            for part in parts:
                raw = part.rstrip(b"\r")
                if raw:
                    yield raw

            if progress is not None:
                pct = min(1.0, scanned / total)
                if pct - last_pct >= PROGRESS_STEP or pct >= 1.0:
                    last_pct = pct
                    progress(pct, f"Scanning day… {pct * 100:.0f}%")

            if not chunk:
                break

        if leftover:
            raw = leftover.rstrip(b"\r")
            if raw:
                yield raw

        if progress is not None:
            progress(1.0, "Scan complete")


def iter_day_lines(
    path: Path | str,
    start: int,
    end: int,
    progress: ProgressCallback | None = None,
) -> Iterable[tuple[str, datetime | None]]:
    """Yield (decoded_line, timestamp_or_None) for [start, end)."""
    for raw in iter_day_raw_lines(path, start, end, progress=progress):
        text = decode_line(raw)
        yield text, parse_timestamp_bytes(raw) or parse_timestamp(text)


def scan_log_for_day(
    path: Path | str,
    target: date,
    progress: ProgressCallback | None = None,
) -> ScanResult:
    """Extract raid chat for ``target`` and loot inside the raid time window."""
    path = Path(path)
    result = ScanResult()

    if not path.is_file():
        result.message = f"Log file not found: {path}"
        return result

    if progress:
        progress(0.0, "Locating selected day in log…")

    day_start, day_end = find_day_bounds(path, target)
    result.day_start_offset = day_start
    result.day_end_offset = day_end

    if day_end <= day_start:
        result.message = f"No log lines found for {target.isoformat()}."
        return result

    raid_lines: list[str] = []
    loot_candidates: list[tuple[str, datetime]] = []
    raid_start: datetime | None = None
    raid_end: datetime | None = None
    result.bytes_scanned = day_end - day_start

    for raw in iter_day_raw_lines(path, day_start, day_end, progress=progress):
        if not _line_may_matter(raw):
            continue

        text = decode_line(raw)
        if is_raid_chat_line(text):
            raid_lines.append(text)
            ts = parse_timestamp_bytes(raw) or parse_timestamp(text)
            if ts is not None:
                if raid_start is None or ts < raid_start:
                    raid_start = ts
                if raid_end is None or ts > raid_end:
                    raid_end = ts
            continue

        if is_loot_line(text):
            ts = parse_timestamp_bytes(raw) or parse_timestamp(text)
            if ts is not None:
                loot_candidates.append((text, ts))

    result.raid_lines = raid_lines

    if raid_start is None or raid_end is None:
        result.message = (
            f"Found {len(raid_lines)} raid-chat line(s) without usable timestamps "
            f"for {target.isoformat()}; loot was not collected."
            if raid_lines
            else f"No raid chat found for {target.isoformat()}; loot was not collected."
        )
        return result

    result.raid_start = raid_start
    result.raid_end = raid_end
    result.loot_lines = [
        line for line, ts in loot_candidates if raid_start <= ts <= raid_end
    ]
    result.message = (
        f"Raid chat: {len(result.raid_lines)} line(s); "
        f"loot: {len(result.loot_lines)} line(s) "
        f"between {raid_start.strftime('%H:%M:%S')} and {raid_end.strftime('%H:%M:%S')}."
    )
    return result
