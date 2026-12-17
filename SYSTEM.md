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

Kept when the line contains `has looted`, for example:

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
2. Stream only that byte range in ~1 MB chunks, carrying a leftover buffer so split lines are not lost.
3. Decode lines as UTF-8, falling back to Windows-1252.
4. Cheap byte prefilter keeps only lines that might contain `raid,` or `looted`; everything else is discarded before decode.
5. Decode and timestamp parse run only on those candidates.
6. Progress is reported against bytes inside the day range (throttled), not the full file size.

## Discord upload

Posts use the saved webhook with username `LootLogBot`. Each file is its own message (caption + `.txt` attachment), in this order:

1. `RaidLogs(YYYY-MM-DD).txt` — raid chat and loot lines merged into one file, sorted chronologically by log timestamp
2. Each roster file under its original filename

A short delay between posts reduces rate-limit issues. After a successful upload, extracted text is cleared from memory and the UI reports that the files were sent.

## Project layout

```text
app/
  main.py                 # entry point
  core/
    config.py             # load/save config.json
    log_parser.py         # day seek + raid/loot extract
    attendance.py         # roster file match
    discord_upload.py     # webhook file posts
  gui/
    window.py             # main window
    theme.qss             # dark high-tech styling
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

## Build a single executable

Double-click or run:

```bat
build_exe.bat
```

This installs PyInstaller if needed and builds from `OpensRaidLoot.spec` into `dist\OpensRaidLoot.exe`. The spec keeps Qt Widgets/Gui/Core (needed for the UI) and strips unused Qt modules such as WebEngine, QML, Multimedia, and 3D so the one-file exe stays smaller without removing app features. Settings are stored as `config.json` in the same folder as the executable. The build uses `assets/opens_raid_loot_icon.ico` for the exe and window icon.

## Icon

| File | Use |
| --- | --- |
| `assets/opens_raid_loot_icon.png` | Transparent master icon |
| `assets/opens_raid_loot_icon.ico` | Windows multi-size icon |
| `app/gui/icon.png` / `icon.ico` | Bundled with the app runtime |
