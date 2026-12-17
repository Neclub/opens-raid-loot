"""Unit checks for parser, attendance, and Discord upload item building."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from app.core.attendance import find_rosters_for_date
from app.core.config import AppConfig, load_config, save_config
from app.core.discord_upload import build_upload_items, merge_raid_and_loot_chronological
from app.core.log_parser import (
    find_day_bounds,
    is_loot_line,
    is_raid_chat_line,
    parse_timestamp,
    scan_log_for_day,
)

SAMPLE_LOG = """\
[Tue Dec 15 23:59:50 2026] Someone says, 'yesterday noise'
[Wed Dec 16 20:00:00 2026] Random combat line
[Wed Dec 16 20:10:00 2026] --EarlyLooter has looted a Before Window Item from a chest .--
[Wed Dec 16 20:27:34 2026] Krelix tells the raid, 'Diminished Shattered Dominion Wrist Armor '
[Wed Dec 16 20:27:34 2026] Krelix tells the raid, '***Bids starting at 30***, you have 30 seconds.'
[Wed Dec 16 20:29:06 2026] Krelix tells the raid, 'Diminished Shattered Dominion Wrist Armor Rogeski 30'
[Wed Dec 16 21:03:26 2026] --Zasanas has looted a Diminished Shattered Dominion Wrist Armor from a wax-covered chest .--
[Wed Dec 16 21:05:08 2026] --Gitko has looted an Amorphous Pearl Earrings from a wax-covered chest .--
[Wed Dec 16 22:00:00 2026] You tell your raid, 'wrap up'
[Wed Dec 16 22:30:00 2026] --LateLooter has looted an After Window Item from a chest .--
[Thu Dec 17 00:00:05 2026] Someone says, 'next day'
"""


class ParserHelpersTests(unittest.TestCase):
    def test_parse_timestamp(self) -> None:
        ts = parse_timestamp(
            "[Wed Dec 16 20:27:34 2026] Krelix tells the raid, 'hi'"
        )
        assert ts is not None
        self.assertEqual(ts.year, 2026)
        self.assertEqual(ts.month, 12)
        self.assertEqual(ts.day, 16)
        self.assertEqual(ts.hour, 20)
        self.assertEqual(ts.minute, 27)
        self.assertEqual(ts.second, 34)

    def test_raid_and_loot_markers(self) -> None:
        self.assertTrue(is_raid_chat_line("X tells the raid, 'a'"))
        self.assertTrue(is_raid_chat_line("You tell the raid, 'a'"))
        self.assertTrue(is_raid_chat_line("You tell your raid, 'a'"))
        self.assertTrue(is_raid_chat_line("X tells your raid, 'a'"))
        self.assertFalse(is_raid_chat_line("Someone says, 'hi'"))
        self.assertTrue(is_loot_line("--Z has looted a Sword from a chest .--"))
        self.assertFalse(is_loot_line("no loot here"))


class ScanLogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.log_path = Path(self.tmp.name) / "eqlog_Test_bristle.txt"
        self.log_path.write_text(SAMPLE_LOG, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_day_bounds_only_selected_day(self) -> None:
        start, end = find_day_bounds(self.log_path, date(2026, 12, 16))
        data = self.log_path.read_bytes()
        slice_text = data[start:end].decode("utf-8")
        self.assertIn("Krelix tells the raid", slice_text)
        self.assertNotIn("yesterday noise", slice_text)
        self.assertNotIn("next day", slice_text)

    def test_scan_loot_window(self) -> None:
        result = scan_log_for_day(self.log_path, date(2026, 12, 16))
        self.assertEqual(len(result.raid_lines), 4)
        loot_blob = "\n".join(result.loot_lines)
        self.assertIn("Zasanas has looted", loot_blob)
        self.assertIn("Gitko has looted", loot_blob)
        self.assertNotIn("Before Window Item", loot_blob)
        # Late loot is after last raid chat (22:00), so excluded.
        self.assertNotIn("After Window Item", loot_blob)
        self.assertIsNotNone(result.raid_start)
        self.assertIsNotNone(result.raid_end)

    def test_no_raid_skips_loot(self) -> None:
        result = scan_log_for_day(self.log_path, date(2026, 12, 15))
        self.assertEqual(result.raid_lines, [])
        self.assertEqual(result.loot_lines, [])
        self.assertIn("No raid chat", result.message)

    def test_bytes_scanned_is_day_range_not_whole_file(self) -> None:
        # Pad a large prefix so the day is a small fraction of the file.
        padding = ("[Mon Dec 01 12:00:00 2026] filler line\n" * 5000)
        big = Path(self.tmp.name) / "big.txt"
        big.write_text(padding + SAMPLE_LOG, encoding="utf-8")
        file_size = big.stat().st_size
        result = scan_log_for_day(big, date(2026, 12, 16))
        self.assertGreater(result.bytes_scanned, 0)
        self.assertLess(result.bytes_scanned, file_size // 2)
        start, end = find_day_bounds(big, date(2026, 12, 16))
        self.assertEqual(result.bytes_scanned, end - start)
        self.assertEqual(len(result.raid_lines), 4)


class AttendanceTests(unittest.TestCase):
    def test_match_ymd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            keep = folder / "RaidRoster_bristle-20261216-210955.txt"
            keep.write_text("1\tYazaru\t130\tShadow Knight\n", encoding="utf-8")
            (folder / "RaidRoster_bristle-20261215-100000.txt").write_text("x", encoding="utf-8")
            (folder / "notes.txt").write_text("nope", encoding="utf-8")
            found = find_rosters_for_date(folder, date(2026, 12, 16))
            self.assertEqual([f.name for f in found], [keep.name])


class DiscordBuildTests(unittest.TestCase):
    def test_merge_chronological(self) -> None:
        raid = [
            "[Wed Dec 16 20:27:34 2026] You tell the raid, 'start'",
            "[Wed Dec 16 20:29:06 2026] You tell the raid, 'award'",
        ]
        loot = [
            "[Wed Dec 16 20:28:00 2026] --X has looted a Sword from a chest .--",
            "[Wed Dec 16 20:30:00 2026] --Y has looted a Shield from a chest .--",
        ]
        merged = merge_raid_and_loot_chronological(raid, loot)
        self.assertEqual(
            [ln.split("] ", 1)[1][:20] for ln in merged],
            [
                "You tell the raid, '",
                "--X has looted a Swo",
                "You tell the raid, '",
                "--Y has looted a Shi",
            ],
        )

    def test_build_order_and_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            roster = Path(tmp) / "RaidRoster_bristle-20261216-210955.txt"
            roster.write_text("roster\n", encoding="utf-8")
            items = build_upload_items(
                date(2026, 12, 16),
                ["[Wed Dec 16 20:27:34 2026] You tell the raid, 'hi'"],
                ["[Wed Dec 16 21:03:26 2026] --Z has looted a Sword from a chest .--"],
                [roster],
            )
            self.assertEqual(
                [i.filename for i in items],
                [
                    "RaidLogs(2026-12-16).txt",
                    roster.name,
                ],
            )
            self.assertIn("tell the raid", items[0].content)
            self.assertIn("has looted", items[0].content)
            # Loot after raid in this sample.
            raid_pos = items[0].content.index("tell the raid")
            loot_pos = items[0].content.index("has looted")
            self.assertLess(raid_pos, loot_pos)

    def test_omit_empty_combined(self) -> None:
        items = build_upload_items(date(2026, 12, 16), [], [], [])
        self.assertEqual(items, [])


class ConfigTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save_config(
                AppConfig(
                    eq_log_path=r"C:\logs\eqlog.txt",
                    attendance_folder=r"C:\rosters",
                    discord_webhook="https://discord.com/api/webhooks/test",
                ),
                path=path,
            )
            loaded = load_config(path)
            self.assertEqual(loaded.eq_log_path, r"C:\logs\eqlog.txt")
            self.assertTrue(loaded.webhook_configured)


class SampleBuildInfoTests(unittest.TestCase):
    """Exercise real sample snippets from Build INFO when present."""

    @classmethod
    def setUpClass(cls) -> None:
        root = Path(__file__).resolve().parents[1]
        cls.build_info = root / "Build INFO"
        if not cls.build_info.is_dir():
            raise unittest.SkipTest("Build INFO folder not present (local samples only)")
        cls.raid_sample = (cls.build_info / "Raid Chat" / "Raid Chat.txt").read_text(
            encoding="utf-8", errors="replace"
        )
        cls.loot_sample = (cls.build_info / "Looted Text" / "Looted Text.txt").read_text(
            encoding="utf-8", errors="replace"
        )
        cls.attendance_dir = cls.build_info / "Attendance"

    def test_sample_markers(self) -> None:
        raid_lines = [
            ln
            for ln in self.raid_sample.splitlines()
            if ln.strip().startswith("[") and "raid," in ln.lower()
        ]
        self.assertGreaterEqual(len(raid_lines), 4)
        self.assertTrue(all(is_raid_chat_line(ln) for ln in raid_lines))
        loot_lines = [
            ln for ln in self.loot_sample.splitlines() if ln.strip().startswith("[")
        ]
        self.assertGreaterEqual(len(loot_lines), 1)
        self.assertTrue(all(is_loot_line(ln) for ln in loot_lines))

    def test_sample_roster_folder(self) -> None:
        found = find_rosters_for_date(self.attendance_dir, date(2026, 12, 16))
        self.assertTrue(found)
        self.assertTrue(found[0].name.startswith("RaidRoster_"))


if __name__ == "__main__":
    unittest.main()
