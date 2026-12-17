# Changelog

All notable changes to Opens Raid Loot are documented in this file.

## [1.0.1] - 2026-12-16

### Added

- `build_exe.bat` packages the app into a single `dist\OpensRaidLoot.exe` with PyInstaller.
- Frozen-build path helpers so the theme loads from the bundle and `config.json` saves next to the `.exe`.
- App icon (cyan hex + amber loot chest with scan lines): transparent PNG/ICO in `assets/`, used by the window and the packaged `.exe`.

### Changed

- Lean `OpensRaidLoot.spec` build: drops unused Qt modules (WebEngine, QML, Multimedia, 3D, etc.) while keeping full GUI, scan, attendance, and Discord upload behavior.

### Fixed

- Frozen exe now finds `theme.qss` and the app icon (paths pointed at the wrong folder inside the bundle, so the high-tech stylesheet never loaded).

### Changed

- Discord upload sends raid chat and loot in one `RaidLogs(YYYY-MM-DD).txt`, lines sorted chronologically (no separate Looted file).

### Performance

- Day scan skips decode/timestamp work on non-raid/non-loot lines (byte prefilter).
- Larger read chunks, throttled progress updates, faster timestamp parse on seeks.
- Chronological Discord merge uses a two-pointer merge; preview editors disable undo.

## [1.0.0] - 2026-12-16

### Added

- Desktop GUI (PySide6) with calendar date selection, EQ log file picker, and attendance folder picker.
- Streaming log parser that binary-searches a selected calendar day in large (`2 GB+`) EverQuest character logs without loading the whole file.
- Raid chat extraction (`tell(s) the/your raid`) for the selected day.
- Loot extraction (`has looted`) limited to the timestamp window from the first to last raid-chat line that day.
- Attendance roster matching by `YYYYMMDD` in `RaidRoster_*-YYYYMMDD-*.txt` filenames.
- Persistent settings (`config.json`) for log path, attendance folder, and Discord webhook URL.
- Settings menu to store the Discord webhook without a large webhook button on the main screen.
- Upload to Discord as captioned `.txt` attachments (`RaidLogs(YYYY-MM-DD).txt`, `Looted(YYYY-MM-DD).txt`, original roster names) via webhook as LootLogBot.
- Clear extracted data from memory after a successful Discord upload.
- `SYSTEM.md` documenting formats, scan rules, and architecture.
