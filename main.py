#!/usr/bin/env python3
"""
LINE Hotspot Notification Bot
Fetches hotspot data from GISTDA directory API and sends notifications to a LINE group.

Usage:
    python main.py           # Run with scheduler
    python main.py --now     # Run once immediately
"""

import argparse
import logging
import time
from datetime import datetime

import schedule

from config import Config
from gistda_excel import TZ_BANGKOK, download_and_parse_excel
from line_bot import send_group_message
from message_formatter import format_hotspot_message
from daily_logger import save_daily_messages
from report_state import load_state, save_state

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def job(config: Config, raise_errors: bool = False) -> None:
    """Fetch hotspots from GISTDA, format & send new ones to LINE, remember what was reported."""
    logger.info("=== Starting hotspot notification job ===")
    logger.info(
        "Window: start=%r end=%r",
        config.WINDOW_START or "(00:00)", config.WINDOW_END or "(now)",
    )

    try:
        now = datetime.now(TZ_BANGKOK)
        state = load_state(now)
        manual_window = bool(config.WINDOW_START or config.WINDOW_END)
        first_run = not state["last_run"]

        # 1. Download and parse GISTDA Excel files
        hotspots, files_downloaded, _ = download_and_parse_excel(
            now=now,
            province_filter=config.PROVINCE_FILTER,
            window_start=config.WINDOW_START,
            window_end=config.WINDOW_END,
        )
        total = len(hotspots)
        if not manual_window:
            reported = set(state["reported"])
            hotspots = [h for h in hotspots if h["hotspot_id"] not in reported]
        logger.info(
            "Parsed %d hotspots from %d files, %d not reported yet.",
            total, files_downloaded, len(hotspots),
        )

        # Period shown in messages: since the previous round, unless set manually
        window_start = config.WINDOW_START or ("" if manual_window else state["last_run"]) or "0000"
        window_end = config.WINDOW_END or now.strftime("%H%M")

        # 2. Format notification message
        messages = format_hotspot_message(
            hotspots=hotspots,
            schedule_times=config.SCHEDULE_TIMES,
            now=now,
            window_start=window_start,
            window_end=window_end,
            mode=config.MESSAGE_MODE,
        )
        logger.info("Formatted %d message bubbles.", len(messages))

        # 3. Save full messages to daily JSON for the website
        save_daily_messages(
            messages=messages,
            window_start=window_start,
            window_end=window_end,
        )

        # 4. Choose what to send: the first round of the day (or a manual window)
        #    always sends the full report; later rounds only send when there is
        #    something new, to stay within the LINE monthly message quota.
        if first_run or manual_window:
            messages_to_send = messages
            logger.info("Full report: sending to LINE.")
        elif hotspots:
            display_start = f"{window_start[:2]}:{window_start[2:]}น."
            display_end = f"{window_end[:2]}:{window_end[2:]}น."
            web_url = "https://comboonsong.github.io/hotspot-line-noti/"
            messages_to_send = [
                f"🔥 พบจุดความร้อนเพิ่มเติม รอบเวลา {display_start} ถึง {display_end} โดยข้อความจะอยู่ใน {web_url}"
            ]
            logger.info("Later round: sending short summary to LINE.")
        else:
            messages_to_send = []
            logger.info("Later round: nothing new, not sending to LINE.")

        # 5. Send to LINE group
        if messages_to_send:
            send_group_message(
                channel_access_token=config.LINE_CHANNEL_ACCESS_TOKEN,
                group_id=config.LINE_GROUP_ID,
                message_texts=messages_to_send,
            )

        # 6. Remember what was reported (only reached if sending succeeded)
        save_state(state, hotspots, now)

        logger.info("=== Job completed successfully ===")

    except Exception as e:
        logger.error("=== Job failed: %s ===", e, exc_info=True)
        if raise_errors:
            raise


def main() -> None:
    parser = argparse.ArgumentParser(
        description="LINE Hotspot Notification Bot — VIIRS hotspot alerts for LINE groups."
    )
    parser.add_argument(
        "--now",
        action="store_true",
        help="Run the notification job once immediately and exit.",
    )
    args = parser.parse_args()

    config = Config()
    config.validate()
    logger.info("Province filter: %s | Mode: %s", config.PROVINCE_FILTER, config.MESSAGE_MODE)
    logger.info("Schedule times: %s", ", ".join(config.SCHEDULE_TIMES))

    if args.now:
        logger.info("Running job immediately (--now flag).")
        job(config, raise_errors=True)  # make the CI run fail visibly
        return

    for t in config.SCHEDULE_TIMES:
        t = t.strip()
        schedule.every().day.at(t).do(job, config=config)
        logger.info("Scheduled job at %s every day.", t)

    logger.info("Scheduler started. Waiting for next job...")
    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()
