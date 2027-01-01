"""
Remembers which hotspots were already reported today (.hotspot_state).

Files from different sources arrive hours apart and out of order, so a single
"latest time" would skip late files. Tracking each hotspot ID does not.
"""

import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

STATE_FILE = ".hotspot_state"


def load_state(now: datetime, path: str = STATE_FILE) -> dict:
    """Return today's state; empty (last_run == "") if no round has run today."""
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        if isinstance(state, dict) and state.get("date") == now.strftime("%Y-%m-%d"):
            return {
                "date": state["date"],
                "last_run": state["last_run"],
                "reported": list(state["reported"]),
            }
    except FileNotFoundError:
        pass
    except (ValueError, KeyError, TypeError) as e:
        logger.warning("Ignoring unreadable state file: %s", e)
    return {"date": now.strftime("%Y-%m-%d"), "last_run": "", "reported": []}


def save_state(state: dict, hotspots: list[dict], now: datetime, path: str = STATE_FILE) -> None:
    """Add *hotspots* to the reported list and write the state file."""
    reported = set(state["reported"]) | {h["hotspot_id"] for h in hotspots}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "date": state["date"],
                "last_run": now.strftime("%H%M"),
                "reported": sorted(reported),
            },
            f,
            indent=1,
        )
        f.write("\n")
