# Opens Raid Loot — System Overview

Opens Raid Loot is a Windows desktop app that extracts one raid day's chat and loot from a large EverQuest character log, gathers that day's attendance roster files, and uploads them to Discord as text attachments.

## Inputs

| Input | How it is chosen | Format |
| --- | --- | --- |
| Character log | File browse | `eqlog_{CHAR}_{SERVER}.txt` |
| Attendance folder | Folder browse | Multiple `RaidRoster_*` files |
| Raid date | Calendar | Calendar day used for timestamps and roster names |
| Discord webhook | Settings → Discord Webhook… | Saved in `config.json` (not committed) |

## EverQuest log lines

Each log line begins with a timestamp:

```text
[Wed Dec 16 20:27:34 2026] …
```

### Raid chat

Kept when the line contains any of:

- `tells the raid,`
- `tell the raid,`
- `tells your raid,`
- `tell your raid,`

Examples include both third-person (`Krelix tells the raid, '…'`) and first-person (`You tell the raid, '…'` / `You tell your raid, '…'`).

### Loot

Kept when the line contains `looted` (case-insensitive), for example:

```text
[Wed Dec 16 21:03:26 2026] --Zasanas has looted a Diminished Shattered Dominion Wrist Armor from a wax-covered chest .--
```

### Loot time window

1. Scan the selected calendar day for raid-chat lines.
2. Take the timestamp of the first and last raid-chat line that day.
3. Keep loot lines only when their timestamp is between those two times (inclusive).
4. If the day has no raid chat, loot is not collected and the UI reports that.

## Attendance files

Filenames look like:

```text
RaidRoster_bristle-20261216-210955.txt
```

Pattern matched: `RaidRoster_*-YYYYMMDD-*.txt` where `YYYYMMDD` is the selected calendar date. Every matching file in the chosen folder is included. Contents are copied as-is.

## Large-file scanning

Character logs can exceed 2 GB. The parser never loads the whole file.

1. Binary-search with file seeks to find the first byte of the selected date and the first byte of the next day.
2. Stream only that byte range in ~4 MB chunks, carrying a leftover buffer so split lines are not lost.
3. Decode lines as UTF-8, falling back to Windows-1252.
4. Cheap byte prefilter keeps only lines that might contain `raid,` or `looted`; everything else is discarded before decode.
5. Decode and timestamp parse run only on those candidates.
6. Progress is reported against bytes inside the day range (throttled), not the full file size.

## Discord upload

Posts use the saved webhook with username `LootLogBot`. Each file is its own message (caption + `.txt` attachment), in this order:

1. `RaidLogs(YYYY-MM-DD).txt` — raid chat and loot lines merged into one file, sorted chronologically by log timestamp
2. Each roster file under its original filename

**Zip rule:** if any single file is larger than 4.5 MB, that file is zipped automatically before sending. The zip uses the original name with `.zip` (for example `RaidLogs(YYYY-MM-DD).zip`), contains the original `.txt`, and its caption ends with "(zipped)". Files at or under 4.5 MB are sent as plain `.txt`. If a file is still over Discord's 10 MB limit after zipping, nothing is sent and the app reports which file is too large.

A short delay between posts reduces rate-limit issues; if Discord answers HTTP 429, the post is retried up to 3 times after the wait Discord requests. After a successful upload, extracted text is cleared from memory and the UI reports that the files were sent.

## Project layout

```text
app/
  main.py                 # entry point
  core/
    config.py             # load/save config.json
    textio.py             # shared UTF-8 / Windows-1252 file reader
    log_parser.py         # day seek + raid/loot extract
    attendance.py         # roster file match
    discord_upload.py     # webhook file posts
    updater.py            # GitHub release check, download, launch installer
  gui/
    window.py             # main window (also colors the selected calendar day)
    theme.qss             # dark high-tech styling (selected calendar day: orange)
installer/
  OpensRaidLoot.iss       # Inno Setup installer script
OpensRaidLoot.spec        # PyInstaller one-folder build
build_exe.bat             # builds app + installer
SYSTEM.md
CHANGELOG.md
requirements.txt
run.bat
config.json               # created on first save; gitignored
```

## Run

```bat
py -3 -m pip install -r requirements.txt
run.bat
```

Or:

```bat
py -3 -m app.main
```

## Build the installer

Requires [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`). Double-click or run:

```bat
build_exe.bat
```

1. Reads the version from `app/__init__.py` (`__version__`).
2. PyInstaller builds the one-folder app from `OpensRaidLoot.spec` into `build\app\OpensRaidLoot\` (`OpensRaidLoot.exe` + `_internal\`), a scratch folder that is not meant to be shared. The spec keeps Qt Widgets/Gui/Core and strips unused Qt modules (WebEngine, QML, Multimedia, 3D, …).
3. Inno Setup compiles `installer\OpensRaidLoot.iss` into `dist\OpensRaidLoot-Setup-<version>.exe`. This is the only file in `dist\`.

The installer is per-user (no admin prompt): it installs to `%LOCALAPPDATA%\Programs\Opens Raid Loot`, adds a Start Menu shortcut (desktop shortcut optional), and registers an uninstaller. Each install first removes the old `_internal\` folder so stale libraries never linger.

Settings for the installed app live in `%APPDATA%\Opens Raid Loot\config.json` (kept on uninstall and update). On first run, a `config.json` left next to an old portable `OpensRaidLoot.exe` is copied there automatically. Source runs keep using `config.json` in the project root.

## Updates

Installed builds check GitHub on startup (in the background, about 1.5 s after the window opens):

1. Ask `https://api.github.com/repos/Neclub/opens-raid-loot/releases/latest` for the newest release (drafts and pre-releases are ignored).
2. If its tag (for example `v1.0.3`) is newer than the running version and it has an asset named `OpensRaidLoot-Setup-<version>.exe`, ask the user whether to download and install it (release notes under "Show Details").
3. On yes: download the installer to `%TEMP%`, verify its size and SHA-256 (from GitHub), run it with `/SILENT /CLOSEAPPLICATIONS`, and close the app. The installer updates the files and relaunches the app.

Offline or GitHub errors are silent. If a scan or upload is running when the check finishes, the prompt is skipped until the next launch. To try the check from source, set `OPENS_RAID_LOOT_CHECK_UPDATES=1`.

### Publishing a release

1. Bump `__version__` in `app/__init__.py` and add a `CHANGELOG.md` entry.
2. Run `build_exe.bat`.
3. Commit and push the changes to `main`.
4. Create a GitHub release tagged `v<version>` and attach `dist\OpensRaidLoot-Setup-<version>.exe` (the name must match exactly), for example:

```bat
gh release create v<version> dist\OpensRaidLoot-Setup-<version>.exe --title "Opens Raid Loot <version>" --notes-file <notes.md>
```

The build uses `assets/opens_raid_loot_icon.ico` for the exe, installer, and window icon.

## Icon

| File | Use |
| --- | --- |
| `assets/opens_raid_loot_icon.png` | Transparent master icon |
| `assets/opens_raid_loot_icon.ico` | Windows multi-size icon |
| `app/gui/icon.png` / `icon.ico` | Bundled with the app runtime |
