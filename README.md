# Opens Raid Loot

Windows desktop app that extracts one raid day's EverQuest raid chat and loot from a large character log, gathers same-day attendance roster files, and uploads them to Discord as text attachments.

## Features

- Calendar date filter for huge `eqlog_*.txt` files (streaming scan; does not load multi‑GB logs into memory)
- Raid chat + loot extraction (loot limited to the raid-chat time window)
- Attendance roster matching by `YYYYMMDD` in `RaidRoster_*` filenames
- Discord webhook upload as **LootLogBot**
- Persistent local settings (`config.json`, not committed)

## Run from source

```bat
py -3 -m pip install -r requirements.txt
run.bat
```

## Build a single `.exe`

```bat
build_exe.bat
```

Output: `dist\OpensRaidLoot.exe`

## Docs

- [SYSTEM.md](SYSTEM.md) — formats, scan rules, architecture
- [CHANGELOG.md](CHANGELOG.md) — version history

## License

Use and modify as you like for your raid team.
