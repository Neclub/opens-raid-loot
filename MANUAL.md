# Opens Raid Loot: User Manual

This manual is for raid leaders using the app. For how it works inside, see [SYSTEM.md](SYSTEM.md).

## Contents

1. [What the app does](#what-the-app-does)
2. [Before you start](#before-you-start)
3. [Install](#install)
4. [First-time setup](#first-time-setup)
5. [Daily use](#daily-use)
6. [The screen](#the-screen)
7. [What gets sent to Discord](#what-gets-sent-to-discord)
8. [Updates](#updates)
9. [Settings and files](#settings-and-files)
10. [Troubleshooting](#troubleshooting)
11. [Uninstall](#uninstall)

## What the app does

After a raid you normally have three things on your computer: a huge EverQuest log, one or more attendance roster files, and a Discord channel where the raid wants the results. Opens Raid Loot connects them:

1. You pick the raid date.
2. It finds that day's raid chat and the loot that was looted during the raid.
3. It finds that day's attendance roster files.
4. You review them in the app and press one button to post everything to Discord.

## Before you start

You need:

- **Your EverQuest character log.** It is named `eqlog_<Character>_<server>.txt` and lives in the `Logs` folder of your EverQuest install. Logging must be turned on in game (type `/log on`), or the file will not contain your raid.
- **Attendance roster files.** In game, the raid window's roster export (`/outputfile raid`) creates files named like `RaidRoster_<server>-20261216-210955.txt`. They are usually saved in your EverQuest folder. The date in the name (`20261216`) is how the app knows which day a roster belongs to.
- **A Discord webhook URL** for the channel that should receive the files (see [Create a Discord webhook](#create-a-discord-webhook)).

## Install

1. Download `OpensRaidLoot-Setup-<version>.exe` from the project's [Releases](https://github.com/Neclub/opens-raid-loot/releases) page.
2. Run it. You do not need administrator rights. It installs for your Windows account only.
3. If Windows shows **"Windows protected your PC"**, click **More info**, then **Run anyway**. This appears because the installer is not code-signed; it does not mean the file is damaged.
4. Finish the wizard. Tick the desktop shortcut option if you want one.
5. Start **Opens Raid Loot** from the Start Menu.

## First-time setup

Do this once. The app remembers it.

### Create a Discord webhook

You need the "Manage Webhooks" permission on the server (or ask an admin to do this step).

1. In Discord, open the channel's settings (gear icon next to the channel name).
2. Go to **Integrations**, then **Webhooks**, then **New Webhook**.
3. Optionally name it and pick the channel.
4. Click **Copy Webhook URL**.

Treat the URL like a password: anyone who has it can post to that channel.

### Enter the webhook in the app

1. In the app, open **Settings**, then **Discord Webhook…**.
2. Paste the URL. It is hidden while typing; click **Show** to check it.
3. Click **Save**. If the URL does not look like a Discord webhook, the app warns you and lets you save it anyway.

The **Webhook set** badge in the top-right of the window turns green.

### Choose your files

On the left panel under **SOURCES**:

- **EverQuest character log:** click **Browse…** and pick your `eqlog_..._....txt` file.
- **Attendance folder:** click **Browse…** and pick the folder that holds your `RaidRoster_...txt` files.

Paths are saved automatically.

## Daily use

1. **Pick the raid date** on the calendar. It starts on today's date, and the selected day is highlighted in orange.
2. Click **Scan Logs**. A progress bar shows the scan. Large logs take only a short time because the app reads just the selected day.
3. **Review the results** (see [The screen](#the-screen)). Check that the raid chat, loot, and rosters look right.
4. Click **Upload to Discord**.
5. When it finishes you see **"The files have been sent to Discord."** The extracted text is then cleared from the app's memory. To send again, scan again.

Tips:

- A raid that runs past midnight spans two calendar days. Scan and upload each day separately.
- You can scan as often as you like before uploading. Changing the date and scanning again replaces the previous results.
- While a scan or upload runs, the date, paths, and Browse buttons are disabled so nothing changes mid-task.

## The screen

**Top banner:** the app name and the webhook badge (green "Webhook set" or red "Webhook not set").

**Left panel**

- **Raid date:** the calendar. The day you picked is shown as an orange box.
- **Sources:** the log file and the attendance folder.

**Right panel**

- **Four counters:**
  - *Raid lines:* how many raid-chat lines were found that day.
  - *Loot lines:* how many loot lines fall inside the raid window.
  - *Rosters:* how many roster files match the date.
  - *Raid window:* the time of the first and last raid-chat line.
- **Summary line:** a short sentence describing the result, or why nothing was found.
- **Preview tabs:**
  - *Raid Chat:* every raid-chat line for the day.
  - *Looted:* loot lines between the first and last raid-chat line.
  - *Attendance:* the list of roster files on the left; the selected file on the right, shown with aligned columns (Group, Name, Level, Class, Role) for easy reading. This is only how it is displayed. The file sent to Discord is the original, untouched.

**Bottom:** the **Scan Logs** button, the **Upload to Discord** button, a progress bar, and a status line.

**Upload to Discord** is enabled only when a webhook is saved and the scan found raid chat or at least one roster.

## What gets sent to Discord

Each file is posted as its own message by a bot called **LootLogBot**, in this order:

1. `RaidLogs(YYYY-MM-DD).txt`: the raid chat and the loot lines together, sorted by time. Only sent if the scan found raid chat or loot.
2. One message per attendance roster file, using the roster's original file name and original contents.

Rules to know:

- **Large files are zipped automatically.** If any single file is bigger than 4.5 MB, it is sent as a `.zip` (for example `RaidLogs(2026-12-16).zip`) containing the same `.txt`. Its message ends with "(zipped)". Smaller files go as plain `.txt`.
- **Size limit.** If a file is still over about 10 MB after zipping, nothing is sent and the app tells you which file is too large.
- **Rate limits.** If Discord asks the app to slow down, it waits and retries up to three times.
- **How loot is chosen.** The app takes the first and last raid-chat line of the day and keeps loot lines between those two times. Loot before the first or after the last raid-chat line is left out. If there is no raid chat that day, no loot is collected.

## Updates

Each time the app opens, it quietly checks GitHub for a newer version. If you are offline, nothing is shown.

If a newer version exists, a box appears: *"Opens Raid Loot X is available. Download and install it now?"* Click **Show Details** to read the release notes.

- **Yes:** the update downloads, is checked for corruption, and installs. The app closes and reopens by itself on the new version. Your settings are kept.
- **No:** nothing changes. You are asked again the next time you open the app.

The check is skipped if a scan or upload is already running.

## Settings and files

| What | Where |
| --- | --- |
| Program files | `%LOCALAPPDATA%\Programs\Opens Raid Loot` |
| Settings (paths, webhook, window layout) | `%APPDATA%\Opens Raid Loot\config.json` |

Your webhook is stored in `config.json` in plain text. Do not share that file. Settings are kept when you update or uninstall.

If you used an older portable version, a `config.json` next to the old `.exe` is copied over automatically the first time the new version runs.

Closing the window during a scan or upload asks you to confirm first, because closing stops the task (an upload may already have sent some files).

## Troubleshooting

| Message or problem | What it means and what to do |
| --- | --- |
| "Missing log" / "Log file not found" | The log path is empty or the file moved. Browse to the log again. |
| "Missing folder" / "Folder not found" | The attendance folder is empty or moved. Browse to it again. |
| "No log lines found for DATE" | The log has no entries for that day. Check the date, and that you picked the right character's log. |
| "No raid chat found for DATE; loot was not collected" | No raid-chat lines on that day, so there is no raid window to collect loot from. Check the date and that you were in a raid. |
| Rosters shows 0 | No file in the attendance folder is named `RaidRoster_..-YYYYMMDD-......txt` for that date. Check the folder and the date in the file names. |
| **Upload to Discord** is greyed out | Either no webhook is saved, or the scan found no raid chat and no rosters. Save a webhook under Settings and scan again. |
| "Discord rejected ... (HTTP 404)" | The webhook was deleted or the URL is wrong. Create a new webhook and save it. |
| "Discord rejected ... (HTTP 401 or 403)" | The webhook URL is invalid. Copy it again from Discord. |
| "... is N MB, over Discord's limit" | A file is too large even after zipping. Nothing was sent. |
| "Upload failed" with a network message | No internet or Discord is unreachable. Try again later. |
| "Windows protected your PC" | The installer is unsigned. Click **More info**, then **Run anyway**. |
| Antivirus flags the installer | This can happen with packaged Python apps (a false positive). Report it to your antivirus vendor, or build the app yourself from source. |

## Uninstall

Open Windows **Settings**, then **Apps**, find **Opens Raid Loot**, and choose **Uninstall**. Your settings folder (`%APPDATA%\Opens Raid Loot`) is left behind. Delete it too if you want to remove your saved webhook and paths.
