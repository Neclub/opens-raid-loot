"""Check GitHub Releases for a newer installer, download it, and launch it.

Uses only the standard library (no ``requests``) so the startup check stays light.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

GITHUB_REPO = "Neclub/opens-raid-loot"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
INSTALLER_ASSET_RE = re.compile(r"^OpensRaidLoot-Setup-[\w.\-]+\.exe$", re.IGNORECASE)
CHECK_TIMEOUT_SECONDS = 8
DOWNLOAD_TIMEOUT_SECONDS = 60
DOWNLOAD_CHUNK = 256 * 1024
ProgressCallback = Callable[[float, str], None]


@dataclass(frozen=True)
class UpdateInfo:
    version: str  # e.g. "1.0.3" (no leading "v")
    notes: str
    asset_name: str
    download_url: str
    size: int
    sha256: str  # lowercase hex, or "" if GitHub did not provide a digest


def parse_version(text: str) -> tuple[int, ...]:
    """``"v1.2.10"`` -> ``(1, 2, 10)``. Non-numeric parts are ignored."""
    return tuple(int(part) for part in re.findall(r"\d+", text or ""))


def is_newer(candidate: str, current: str) -> bool:
    cand = parse_version(candidate)
    cur = parse_version(current)
    if not cand:
        return False
    width = max(len(cand), len(cur))
    return cand + (0,) * (width - len(cand)) > cur + (0,) * (width - len(cur))


def _request(url: str, accept: str) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        headers={"Accept": accept, "User-Agent": "OpensRaidLoot-Updater"},
    )


def update_from_release(release: dict, current_version: str) -> UpdateInfo | None:
    """Return update details if ``release`` (GitHub API JSON) is newer and has an installer."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    tag = str(release.get("tag_name") or "")
    if not is_newer(tag, current_version):
        return None
    for asset in release.get("assets") or []:
        name = str(asset.get("name") or "")
        if not INSTALLER_ASSET_RE.match(name):
            continue
        url = str(asset.get("browser_download_url") or "")
        if not url.startswith("https://"):
            continue
        digest = str(asset.get("digest") or "")
        sha256 = digest.split(":", 1)[1].lower() if digest.lower().startswith("sha256:") else ""
        return UpdateInfo(
            version=".".join(str(p) for p in parse_version(tag)),
            notes=str(release.get("body") or "").strip(),
            asset_name=name,
            download_url=url,
            size=int(asset.get("size") or 0),
            sha256=sha256,
        )
    return None


def check_for_update(current_version: str, *, opener=urllib.request.urlopen) -> UpdateInfo | None:
    """Ask GitHub for the latest release. Returns None if up to date.

    Network or parsing problems raise ``OSError`` / ``ValueError``; callers
    should treat those as "no update" and stay quiet.
    """
    req = _request(LATEST_RELEASE_API, "application/vnd.github+json")
    with opener(req, timeout=CHECK_TIMEOUT_SECONDS) as response:
        release = json.loads(response.read().decode("utf-8"))
    return update_from_release(release, current_version)


def download_update(
    info: UpdateInfo,
    *,
    dest_dir: Path | None = None,
    progress: ProgressCallback | None = None,
    opener=urllib.request.urlopen,
) -> Path:
    """Download the installer to a temp folder and verify its size and SHA-256."""
    folder = Path(dest_dir or tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / info.asset_name
    partial = target.with_suffix(target.suffix + ".part")

    hasher = hashlib.sha256()
    received = 0
    req = _request(info.download_url, "application/octet-stream")
    with opener(req, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response, partial.open("wb") as out:
        total = info.size or int(response.headers.get("Content-Length") or 0)
        while True:
            chunk = response.read(DOWNLOAD_CHUNK)
            if not chunk:
                break
            out.write(chunk)
            hasher.update(chunk)
            received += len(chunk)
            if progress and total:
                progress(min(1.0, received / total), f"Downloading {info.asset_name}…")

    try:
        if info.size and received != info.size:
            raise OSError(f"Download incomplete ({received} of {info.size} bytes).")
        if info.sha256 and hasher.hexdigest() != info.sha256:
            raise OSError("Downloaded file failed its checksum check.")
        partial.replace(target)
    except OSError:
        partial.unlink(missing_ok=True)
        raise
    return target


def launch_installer(installer: Path) -> None:
    """Start the installer silently in its own process; the app should exit right after.

    The installer closes this app if it is still running, updates it, and
    relaunches it when done.
    """
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [str(installer), "/SILENT", "/SP-", "/NOCANCEL", "/CLOSEAPPLICATIONS"],
        creationflags=flags,
        close_fds=True,
    )
