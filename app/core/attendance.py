"""Match and load EverQuest raid attendance roster files by date."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.core.textio import read_text_fallback

# RaidRoster_bristle-20261216-210955.txt
ROSTER_RE = re.compile(
    r"^RaidRoster_.+-(?P<ymd>\d{8})-\d{6}\.txt$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RosterFile:
    path: Path
    ymd: str

    @property
    def name(self) -> str:
        return self.path.name

    def read_text(self) -> str:
        return read_text_fallback(self.path)


# Meaning of the leading roster columns; later columns are EQ flags without a known label.
ROSTER_HEADERS = ("Group", "Name", "Level", "Class", "Role")
COLUMN_GAP = "  "


def format_roster_table(text: str) -> str:
    """Lay out a tab-separated roster as aligned columns for the preview.

    Adds a header row, drops columns that are empty on every row, and puts a
    blank line between raid groups. Lines without tabs are kept as-is.
    """
    rows: list[list[str]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        rows.append([cell.strip() for cell in line.split("\t")] if "\t" in line else [line])

    table_rows = [r for r in rows if len(r) > 1]
    if not table_rows:
        return text

    width = max(len(r) for r in table_rows)
    for r in table_rows:
        r.extend([""] * (width - len(r)))
    keep = [i for i in range(width) if any(r[i] for r in table_rows)]

    header = [ROSTER_HEADERS[i] if i < len(ROSTER_HEADERS) else "" for i in keep]
    widths = [
        max(len(header[n]), *(len(r[i]) for r in table_rows)) for n, i in enumerate(keep)
    ]

    def render(cells: list[str]) -> str:
        return COLUMN_GAP.join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()

    out = [render(header), render(["-" * w for w in widths])]
    previous_group: str | None = None
    for r in rows:
        if len(r) == 1:
            out.append(r[0])
            continue
        if previous_group is not None and r[0] != previous_group:
            out.append("")
        previous_group = r[0]
        out.append(render([r[i] for i in keep]))
    return "\n".join(out) + "\n"


def date_to_ymd(target: date) -> str:
    return target.strftime("%Y%m%d")


def find_rosters_for_date(folder: Path | str, target: date) -> list[RosterFile]:
    """Return roster files whose filename date matches ``target``, sorted by name."""
    folder_path = Path(folder)
    if not folder_path.is_dir():
        return []

    wanted = date_to_ymd(target)
    matches: list[RosterFile] = []
    for entry in folder_path.iterdir():
        if not entry.is_file():
            continue
        match = ROSTER_RE.match(entry.name)
        if not match:
            continue
        if match.group("ymd") != wanted:
            continue
        matches.append(RosterFile(path=entry, ymd=wanted))

    matches.sort(key=lambda r: r.name.lower())
    return matches
