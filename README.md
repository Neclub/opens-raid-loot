# Opens Raid Loot

Windows desktop app for EverQuest raid leaders. Pick a raid date and it pulls that day's **raid chat**, the **loot** handed out during the raid, and the day's **attendance roster** files, then posts them to your Discord channel as text attachments.

It reads multi-gigabyte character logs quickly because it jumps straight to the selected day instead of loading the whole file.

## Features

- Calendar date picker for huge `eqlog_*.txt` character logs (streaming scan, low memory)
- Raid chat extraction (`tells the raid`, `tell your raid`, and similar lines)
- Loot extraction limited to the raid window (first to last raid-chat line that day)
- Attendance roster matching by date in `RaidRoster_*` filenames, with an aligned preview
- One-click Discord webhook upload as **LootLogBot**; files over 4.5 MB are zipped automatically
- Remembers your paths, webhook, and window layout
- Installer with an automatic update check against GitHub Releases

## Install

1. Download `OpensRaidLoot-Setup-<version>.exe` from [Releases](https://github.com/Neclub/opens-raid-loot/releases).
2. Run it. No administrator rights are needed; it installs for your Windows account only.
3. Start **Opens Raid Loot** from the Start Menu.

> **Windows may show "Windows protected your PC".** The installer is not code-signed, so Windows SmartScreen does not recognize the publisher. Click **More info**, then **Run anyway**. Some antivirus programs also flag apps packaged this way; the project is open source if you want to check it or build it yourself.

The app checks GitHub for a newer version each time it opens. If one is available it asks whether to download and install it; nothing happens unless you say yes.

New here? Read the [User Manual](MANUAL.md) for setup (including how to create the Discord webhook) and day-to-day use.

## Run from source

```bat
py -3 -m pip install -r requirements.txt
run.bat
```

Requires Python 3 on Windows. To try the update check from source, set the environment variable `OPENS_RAID_LOOT_CHECK_UPDATES=1` first.

## Build the installer

Requires Python 3 and Inno Setup 6 (`winget install JRSoftware.InnoSetup`).

```bat
build_exe.bat
```

Output: `dist\OpensRaidLoot-Setup-<version>.exe` (the only file in `dist\`). See [SYSTEM.md](SYSTEM.md) for how to publish a release so installed copies can update.

## Docs

- [MANUAL.md](MANUAL.md) — user manual: setup, daily use, troubleshooting
- [SYSTEM.md](SYSTEM.md) — formats, scan rules, architecture, release process
- [CHANGELOG.md](CHANGELOG.md) — version history

## License

Use and modify as you like for your raid team.
