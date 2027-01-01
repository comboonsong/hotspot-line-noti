"""
Message formatter for LINE hotspot notifications.

Formats hotspot data (from GISTDA Excel) into Thai notification messages.
Produces two views:
  1) Grouped by satellite source (แบ่งตามแหล่งข้อมูล)
  2) Grouped by district (แบ่งตามอำเภอ)
"""

import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

# Thai Buddhist Era offset
BE_OFFSET = 543

# Thai month abbreviations
THAI_MONTHS = [
    "", "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.",
    "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.",
]

# Thailand timezone
TZ_BANGKOK = timezone(timedelta(hours=7))

# Satellite display order
SAT_ORDER = {"NOAA-20": 0, "NOAA-20 - GISTDA": 1, "NOAA-21": 2, "NOAA-21 - GISTDA": 3}

# Maximum hotspots per bubble in satellite-based format
MAX_HOTSPOTS_PER_BUBBLE = 40

# Section separators
SEP_BY_SOURCE = (
    "\n"
    "\n"
    "📡 แบ่งตามแหล่งข้อมูล 📡\n"
    "\n"
    "\n"
)
SEP_BY_DISTRICT = (
    "\n"
    "\n"
    "🏘️ แบ่งตามอำเภอ 🏘️\n"
    "\n"
    "\n"
)


def _format_thai_date(dt: datetime) -> str:
    """Format datetime to Thai date string, e.g. '23 ก.พ. 2569'."""
    thai_year = dt.year + BE_OFFSET
    return f"{dt.day} {THAI_MONTHS[dt.month]} {thai_year}"


def _format_time(time_str: str) -> str:
    """Format time string like '0637' or '1337' to 'HH:MMน.'."""
    if len(time_str) == 4 and time_str.isdigit():
        return f"{time_str[:2]}:{time_str[2:]}น."
    return time_str


# ---------------------------------------------------------------------------
# Satellite-based format (แบ่งตามแหล่งข้อมูล)
# ---------------------------------------------------------------------------

def _format_district_bubbles(
    spots: list[dict], intro_line: str | None = None,
) -> list[str]:
    """
    Format hotspots (from a single satellite+time combo) into bubble(s).

    Groups by (sub_district, district) and splits at
    MAX_HOTSPOTS_PER_BUBBLE.  *intro_line* is prepended to the very first
    bubble if provided.
    """
    # Sub-group by (sub_district, district)
    area_groups: dict[tuple[str, str], list[dict]] = {}
    for spot in spots:
        key = (spot.get("sub_district_th", ""), spot.get("district_th", ""))
        area_groups.setdefault(key, []).append(spot)

    bubbles: list[str] = []
    current_lines: list[str] = []
    hotspot_count = 0

    if intro_line:
        current_lines.append(intro_line)

    for (sub_district, district), area_spots in area_groups.items():
        for i, spot in enumerate(area_spots):
            if hotspot_count >= MAX_HOTSPOTS_PER_BUBBLE:
                if i > 0:
                    remaining = len(area_spots) - i
                    current_lines.append(
                        f"ต.{sub_district} อ.{district} "
                        f"จุดความร้อน {remaining} จุด ที่เหลือระบุในข้อความถัดไป"
                    )
                bubbles.append("\n".join(current_lines))
                current_lines = []
                hotspot_count = 0

            if i == 0:
                current_lines.append(
                    f"ต.{sub_district} อ.{district} จำนวน {len(area_spots)} จุด"
                )
            elif hotspot_count == 0:
                remaining = len(area_spots) - i
                current_lines.append(
                    f"ต.{sub_district} อ.{district} (ต่อ) จำนวน {remaining} จุด"
                )

            gmap = spot.get("google_maps_link", "")
            area = spot.get("responsible_area", "")
            current_lines.append(f"{gmap} ({area})")
            hotspot_count += 1

    if current_lines:
        bubbles.append("\n".join(current_lines))

    return bubbles


def _format_by_satellite(hotspots: list[dict], should_separate: bool) -> list[str]:
    """
    Format hotspots grouped by satellite → time → area.

    Returns content-only bubbles (no header / ending).

    When should_separate is True:
      - Each satellite + time combination starts a **new bubble** with an
        intro line showing the total count for that combo.
      - Within each satellite + time combo, hotspots are grouped by
        district (อำเภอ), sorted by count descending.
      - Districts with more than MAX_HOTSPOTS_PER_BUBBLE hotspots get
        exclusive bubble(s), not mixed with other districts.
      - Smaller districts are packed together into bubbles without
        exceeding MAX_HOTSPOTS_PER_BUBBLE per bubble.
      - The intro line only appears at the top of the **first** bubble
        of each satellite + time combo; continuation bubbles (due to
        40-limit splits or separate district groups) do not repeat it.
    When should_separate is False:
      - All hotspots are combined into one bubble.
    """
    # Group: { satellite_name: { th_time: [hotspots] } }
    sat_groups: dict[str, dict[str, list[dict]]] = {}
    for spot in hotspots:
        sat_name = spot.get("satellite_name", "unknown")
        th_time = spot.get("th_time", "0000")
        sat_groups.setdefault(sat_name, {}).setdefault(th_time, []).append(spot)

    sorted_sats = sorted(
        sat_groups.items(), key=lambda x: SAT_ORDER.get(x[0], 99)
    )

    if not should_separate:
        # ---------- combined into one bubble (unchanged) ----------
        combined_lines: list[str] = []
        for satellite_name, time_groups in sorted_sats:
            for th_time_raw, spots in sorted(time_groups.items()):
                th_time = _format_time(th_time_raw)
                intro_line = (
                    f"พบจุดความร้อนจากดาวเทียม {satellite_name} ระบบ VIIRS "
                    f"รอบเวลา {th_time} จำนวน {len(spots)} จุด ดังนี้"
                )
                sat_lines: list[str] = []
                if combined_lines:
                    combined_lines.append("")
                sat_lines.append(intro_line)

                area_groups: dict[tuple[str, str], list[dict]] = {}
                for spot in spots:
                    key = (spot.get("sub_district_th", ""), spot.get("district_th", ""))
                    area_groups.setdefault(key, []).append(spot)

                for (sub_district, district), area_spots in area_groups.items():
                    sat_lines.append(
                        f"ต.{sub_district} อ.{district} จำนวน {len(area_spots)} จุด"
                    )
                    for spot in area_spots:
                        gmap = spot.get("google_maps_link", "")
                        area = spot.get("responsible_area", "")
                        sat_lines.append(f"{gmap} ({area})")

                combined_lines.extend(sat_lines)

        return ["\n".join(combined_lines)] if combined_lines else []

    # ---------- should_separate = True ----------
    bubbles: list[str] = []

    for satellite_name, time_groups in sorted_sats:
        for th_time_raw, spots in sorted(time_groups.items()):
            th_time = _format_time(th_time_raw)

            intro_line = (
                f"พบจุดความร้อนจากดาวเทียม {satellite_name} ระบบ VIIRS "
                f"รอบเวลา {th_time} จำนวน {len(spots)} จุด ดังนี้"
            )

            # 1. Group this sat+time's hotspots by district
            district_map: dict[str, list[dict]] = {}
            for spot in spots:
                district = spot.get("district_th", "")
                district_map.setdefault(district, []).append(spot)

            # 2. Sort districts by count descending
            sorted_districts = sorted(
                district_map.items(), key=lambda x: len(x[1]), reverse=True
            )

            # 3. Build district bubble groups (max 40 per group)
            bubble_groups: list[list[dict]] = []
            packing: list[dict] = []
            packing_count = 0

            for _district, d_spots in sorted_districts:
                if len(d_spots) > MAX_HOTSPOTS_PER_BUBBLE:
                    if packing:
                        bubble_groups.append(packing)
                        packing = []
                        packing_count = 0
                    bubble_groups.append(d_spots)
                else:
                    if packing_count + len(d_spots) > MAX_HOTSPOTS_PER_BUBBLE:
                        if packing:
                            bubble_groups.append(packing)
                        packing = list(d_spots)
                        packing_count = len(d_spots)
                    else:
                        packing.extend(d_spots)
                        packing_count += len(d_spots)

            if packing:
                bubble_groups.append(packing)

            # 4. Format each group — intro only on first bubble
            is_first = True
            for group_spots in bubble_groups:
                sub_bubbles = _format_district_bubbles(
                    group_spots, intro_line if is_first else None,
                )
                bubbles.extend(sub_bubbles)
                if is_first and sub_bubbles:
                    is_first = False

    return bubbles


# ---------------------------------------------------------------------------
# District-based format (แบ่งตามอำเภอ)
# ---------------------------------------------------------------------------

def _format_by_district(hotspots: list[dict], should_separate: bool) -> list[str]:
    """
    Format hotspots grouped by district → sub-district.

    Each hotspot line includes responsible_area, time, and satellite name.
    Districts are sorted by total hotspot count descending.
    Sub-districts within each district are also sorted by count descending.

    Returns content-only bubbles (no header / ending).
    If should_separate, one bubble per district; otherwise one combined bubble.
    """
    # Group: { district: { sub_district: [hotspots] } }
    district_groups: dict[str, dict[str, list[dict]]] = {}
    for spot in hotspots:
        district = spot.get("district_th", "")
        sub_district = spot.get("sub_district_th", "")
        district_groups.setdefault(district, {}).setdefault(sub_district, []).append(spot)

    # Sort districts by total count descending
    sorted_districts = sorted(
        district_groups.items(),
        key=lambda x: sum(len(spots) for spots in x[1].values()),
        reverse=True,
    )

    bubbles: list[str] = []
    combined_lines: list[str] = []

    for district, sub_groups in sorted_districts:
        district_total = sum(len(spots) for spots in sub_groups.values())
        dist_lines: list[str] = [
            f"อ.{district} พบจุดความร้อนทั้งหมด {district_total} จุด",
        ]

        # Sort sub-districts by count descending
        sorted_subs = sorted(
            sub_groups.items(),
            key=lambda x: len(x[1]),
            reverse=True,
        )

        for sub_district, spots in sorted_subs:
            dist_lines.append(f"ต.{sub_district} จำนวน {len(spots)} จุด")

            # Sort spots by time then satellite for consistent ordering
            sorted_spots = sorted(
                spots,
                key=lambda s: (
                    s.get("th_time", "0000"),
                    SAT_ORDER.get(s.get("satellite_name", ""), 99),
                ),
            )

            for spot in sorted_spots:
                gmap = spot.get("google_maps_link", "")
                area = spot.get("responsible_area", "")
                th_time = _format_time(spot.get("th_time", "0000"))
                sat_name = spot.get("satellite_name", "")
                dist_lines.append(f"{gmap} ({area}, รอบเวลา {th_time} ดาวเทียม {sat_name})")

        if should_separate:
            bubbles.append("\n".join(dist_lines))
        else:
            if combined_lines:
                combined_lines.append("")
            combined_lines.extend(dist_lines)

    if not should_separate:
        return ["\n".join(combined_lines)] if combined_lines else []
    return bubbles


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def format_hotspot_message(
    hotspots: list[dict],
    schedule_times: list[str],
    now: datetime | None = None,
    window_start: str = "",
    window_end: str = "",
    mode: str = "satellite",
) -> list[str]:
    """
    Format hotspot data into Thai notification messages.

    Args:
        hotspots: List of hotspot dicts from gistda_excel.
        schedule_times: Scheduled time strings (for future use).
        now: Current datetime (defaults to now in Bangkok timezone).
        window_start: Time window start in HHMM (e.g. "0000"). Used in
                      the no-hotspot message.
        window_end:   Time window end   in HHMM (e.g. "0525").
        mode: Output format — "satellite" (default), "district", or "both".

    Returns:
        List of formatted Thai message strings (bubbles) to send.
    """
    if now is None:
        now = datetime.now(TZ_BANGKOK)

    today_str = _format_thai_date(now)
    current_time_str = f"{now.strftime('%H:%M')}น."

    # Headers
    header_sat = (
        "เรียน ผู้บริหารและผู้เกี่ยวข้อง\n"
        f"     สนง.ทสจ. ลำพูน ขอรายงานข้อมูลจุดความร้อน วันที่ {today_str}"
    )
    header_dist = (
        "เรียน ผู้บริหารและผู้เกี่ยวข้อง\n"
        f"     สนง.ทสจ. ลำพูน ขอรายงานข้อมูลจุดความร้อน วันที่ {today_str} "
        "โดยมีอำเภอที่พบจุดความร้อนจากดาวเทียมระบบ VIIRS ดังนี้"
    )
    ending = "จึงเรียนมาเพื่อโปรดพิจารณา"

    # No hotspots scenario
    if not hotspots:
        # Build display strings from explicit window params
        def _hhmm_display(hhmm: str) -> str:
            return f"{hhmm[:2]}:{hhmm[2:]}น." if len(hhmm) == 4 and hhmm.isdigit() else hhmm

        if window_start:
            start_display = _hhmm_display(window_start)
        else:
            start_display = "00:00น." if now.hour < 12 else "12:00น."

        if window_end:
            end_display = _hhmm_display(window_end)
        else:
            end_display = current_time_str

        base = f"ไม่พบจุดความร้อนในพื้นที่จังหวัดลำพูน รอบ {start_display} ถึง {end_display}"
        return [f"{header_sat}\n{base}\n\n{ending}"]

    should_separate = len(hotspots) >= 11

    include_sat = mode in ("satellite", "both")
    include_dist = mode in ("district", "both")

    all_bubbles: list[str] = []

    if should_separate:
        if include_sat:
            sat_bubbles = _format_by_satellite(hotspots, should_separate)
            if include_dist:
                all_bubbles.append(SEP_BY_SOURCE)
            all_bubbles.append(header_sat)
            # Append ending to the last content bubble
            if sat_bubbles:
                sat_bubbles[-1] += f"\n\n{ending}"
            all_bubbles.extend(sat_bubbles)

        if include_dist:
            dist_bubbles = _format_by_district(hotspots, should_separate)
            if include_sat:
                all_bubbles.append(SEP_BY_DISTRICT)
            all_bubbles.append(header_dist)
            all_bubbles.extend(dist_bubbles)
            all_bubbles.append(ending)
    else:
        if include_sat:
            sat_bubbles = _format_by_satellite(hotspots, should_separate)
            parts_sat = []
            if include_dist:
                parts_sat.extend([SEP_BY_SOURCE, ""])
            parts_sat.append(header_sat)
            parts_sat.extend(sat_bubbles)
            parts_sat.append(f"\n{ending}")
            all_bubbles.append("\n".join(parts_sat))

        if include_dist:
            dist_bubbles = _format_by_district(hotspots, should_separate)
            parts_dist = []
            if include_sat:
                parts_dist.extend([SEP_BY_DISTRICT, ""])
            parts_dist.append(header_dist)
            parts_dist.extend(dist_bubbles)
            parts_dist.append(f"\n{ending}")
            all_bubbles.append("\n".join(parts_dist))

    return all_bubbles
