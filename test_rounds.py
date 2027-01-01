#!/usr/bin/env python3
"""
Offline tests for the notification rounds (no internet, nothing sent to LINE).

Usage:
    python test_rounds.py
"""

import logging
import os
import tempfile
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest import mock

import daily_logger
import gistda_excel
import main
from config import Config


def spot(hotspot_id: str, th_time: str, satellite: str) -> dict:
    return {
        "hotspot_id": hotspot_id,
        "th_time": th_time,
        "sub_district_th": "ป่าไผ่",
        "district_th": "ลี้",
        "province_th": "ลำพูน",
        "responsible_area": "ป่าสงวนแห่งชาติ",
        "google_maps_link": "http://maps.google.com/maps?q=17.8,99.0",
        "satellite_name": satellite,
    }


NIGHT = spot("night", "0153", "NOAA-21")
FAST = spot("fast", "1421", "NOAA-20 - GISTDA")
LATE = spot("late", "1324", "NOAA-21")  # earlier pass, but its file arrives later


class RoundsTest(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)  # state and web files go here, not in the project

        self.config = Config()
        self.config.WINDOW_START = self.config.WINDOW_END = ""
        self.config.MESSAGE_MODE = "satellite"

    def run_round(self, day: int, hhmm: str, available: list[dict], line_error=None):
        """Run one round; return the messages sent to LINE, or None if silent."""
        now = datetime(2027, 1, day, int(hhmm[:2]), int(hhmm[2:]), tzinfo=gistda_excel.TZ_BANGKOK)
        clock = mock.Mock(now=lambda tz=None: now)
        files = [
            {"filename": s["hotspot_id"], "display_name": s["satellite_name"],
             "th_time": s["th_time"], "url": s["hotspot_id"]}
            for s in available
        ]
        response = SimpleNamespace(content=b"", raise_for_status=lambda: None)
        with (
            mock.patch.object(main, "datetime", clock),
            mock.patch.object(daily_logger, "datetime", clock),
            mock.patch.object(gistda_excel, "list_today_files", return_value=files),
            mock.patch.object(gistda_excel.requests, "get", return_value=response),
            mock.patch.object(gistda_excel, "_parse_excel_sheet", side_effect=[[s] for s in available]),
            mock.patch.object(main, "send_group_message", side_effect=line_error) as send,
        ):
            main.job(self.config, raise_errors=True)
        return send.call_args.kwargs["message_texts"] if send.called else None

    def reported(self) -> list[str]:
        now = datetime(2027, 1, 2, 23, 0)
        return main.load_state(now)["reported"]

    def test_first_round_always_sends(self):
        self.assertIn("ไม่พบจุดความร้อน", self.run_round(2, "0540", [])[0])

    def test_late_file_is_still_reported(self):
        self.run_round(2, "0540", [NIGHT])
        self.assertIsNotNone(self.run_round(2, "1440", [NIGHT, FAST]))
        self.assertIsNotNone(self.run_round(2, "1635", [NIGHT, FAST, LATE]))
        self.assertEqual(self.reported(), ["fast", "late", "night"])

    def test_silent_when_nothing_new(self):
        self.run_round(2, "0540", [NIGHT])
        self.assertIsNone(self.run_round(2, "0720", [NIGHT]))

    def test_only_new_hotspots_are_formatted(self):
        self.run_round(2, "0540", [NIGHT])
        with mock.patch.object(main, "format_hotspot_message", wraps=main.format_hotspot_message) as fmt:
            self.run_round(2, "1440", [NIGHT, FAST])
        self.assertEqual([h["hotspot_id"] for h in fmt.call_args.kwargs["hotspots"]], ["fast"])

    def test_failed_send_is_retried_next_round(self):
        self.run_round(2, "0540", [])
        with self.assertRaises(RuntimeError):
            self.run_round(2, "1440", [FAST], line_error=RuntimeError("LINE down"))
        self.assertIsNotNone(self.run_round(2, "1635", [FAST]))

    def test_new_day_starts_fresh(self):
        self.run_round(1, "1635", [FAST])
        self.assertIn("ไม่พบจุดความร้อน", self.run_round(2, "0540", [])[0])
        self.assertEqual(self.reported(), [])

    def test_old_state_format_is_ignored(self):
        with open(".hotspot_state", "w") as f:
            f.write("1416\n")
        self.assertIsNotNone(self.run_round(2, "0540", []))


if __name__ == "__main__":
    unittest.main()
