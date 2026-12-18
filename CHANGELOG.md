# Changelog

All notable changes to Opens Raid Loot are documented in this file.

## [1.0.2] - 2026-12-17

### Added

- `MANUAL.md` user manual (setup, creating a Discord webhook, daily use, troubleshooting) and a refreshed `README.md` with install notes, including the SmartScreen warning for the unsigned installer.
- Attendance preview shows the roster in aligned columns with a header (display only; the uploaded file is unchanged).
- Windows installer (`OpensRaidLoot-Setup-<version>.exe`, Inno Setup): per-user install with no admin prompt, Start Menu shortcut, optional desktop shortcut, uninstaller.
- Update check on startup: if GitHub has a newer release with an installer, the app asks whether to download and install it, verifies the download, runs the installer silently, and relaunches.
- Settings for the installed app are stored in `%APPDATA%\Opens Raid Loot\config.json`; an old `config.json` next to the portable exe is copied over on first run.
- Any single file over 4.5 MB is zipped automatically before it is sent to Discord (for example `RaidLogs(YYYY-MM-DD).zip`, caption marked "(zipped)"). Smaller files are sent as plain `.txt` as before.
- Clear "file too large" message (checked before anything is sent) if a file is still over Discord's limit after zipping.
- Window size, position, and splitter layout are remembered between runs.
- Webhook dialog warns if the URL does not look like a Discord webhook (it can still be saved).
- Closing the window during a scan or upload asks for confirmation and stops the worker cleanly.

### Changed

- Rate-limited uploads (HTTP 429) now retry up to 3 times, waiting the time Discord asks for.
- Browse buttons are disabled while a scan or upload is running; typed paths are saved when you finish editing.
- The selected day on the calendar is now a bright orange box with dark, bold text (it was dark on dark and hard to see). Weekend days no longer keep their red text when selected.
- Code cleanup: one shared worker-thread helper, a `MetricBlock` widget, a shared text-file reader, unused constants removed, muted label color moved into `theme.qss`.
- PyInstaller now builds a one-folder app (packaged by the installer) instead of a single exe, so the app starts faster.

### Fixed

- About box showed 1.0.0; the version now comes from one place (`app.__version__`).
- A rate-limit retry could resend an empty attachment because the file stream had already been read.
- Closing the window mid-scan could crash with "QThread destroyed while running".

## [1.0.1] - 2026-12-16

### Added

- `build_exe.bat` packages the app into a single `dist\OpensRaidLoot.exe` with PyInstaller.
- Frozen-build path helpers so the theme loads from the bundle and `config.json` saves next to the `.exe`.
- App icon (cyan hex + amber loot chest with scan lines): transparent PNG/ICO in `assets/`, used by the window and the packaged `.exe`.

### Changed

- Lean `OpensRaidLoot.spec` build: drops unused Qt modules (WebEngine, QML, Multimedia, 3D, etc.) while keeping full GUI, scan, attendance, and Discord upload behavior.
- Discord upload sends raid chat and loot in one `RaidLogs(YYYY-MM-DD).txt`, lines sorted chronologically (no separate Looted file).

### Fixed

- Frozen exe now finds `theme.qss` and the app icon (paths pointed at the wrong folder inside the bundle, so the high-tech stylesheet never loaded).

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
