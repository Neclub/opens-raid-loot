"""Match and load EverQuest raid attendance roster files by date."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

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
        try:
            return self.path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return self.path.read_text(encoding="windows-1252", errors="replace")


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
