"""Generate charging-window test cases, with expected answers, for POST /api/v1/schedules.

This module is a test oracle: it works out the right answer to each case from the written
specification, never from the API's code, so it imports nothing from api/. It also uses a
different method on purpose, classifying every real minute of a window where the API splits the
window by hour, so the two are unlikely to share a mistake and any disagreement is worth a look.
"""

import argparse
import csv
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

COLUMNS = [
    "case_id",
    "family",
    "description",
    "tz",
    "plug_in_at",
    "ready_by",
    "expected_status",
    "expected_window_hours",
    "expected_off_peak_hours",
]

HOLIDAYS = {date(2026, 12, 25), date(2027, 1, 1), date(2027, 2, 15), date(2027, 3, 26)}
MAX_WINDOW = timedelta(hours=48)

TORONTO = "America/Toronto"
DST_ZONES = {TORONTO: "TOR", "America/Vancouver": "VAN", "Europe/London": "LON"}
OTHER_ZONES = {"Asia/Dubai": "DXB", "Asia/Kolkata": "KOL", "UTC": "UTC"}

HOUR = timedelta(hours=1)
MINUTE = timedelta(minutes=1)
DAY = timedelta(days=1)


# --- The oracle: the rules of the specification ---


def period(local: datetime) -> str:
    """Price period for a local clock time."""
    if local.weekday() >= 5 or local.date() in HOLIDAYS:
        return "off_peak"
    if 7 <= local.hour < 11 or 17 <= local.hour < 19:
        return "on_peak"
    if 11 <= local.hour < 17:
        return "mid_peak"
    return "off_peak"


def to_utc(local: datetime, zone: ZoneInfo) -> datetime | None:
    """The instant of a local time, or None if the clock skips it (spring-forward gap)."""
    # fold=0 selects the first occurrence of a time that happens twice.
    instant = local.replace(tzinfo=zone, fold=0).astimezone(timezone.utc)
    # A skipped time does not survive the round trip through UTC.
    if instant.astimezone(zone).replace(tzinfo=None) != local:
        return None
    return instant


def expect(tz: str, plug_in_at: datetime, ready_by: datetime) -> tuple[int, str, str]:
    """Expected status, window hours and off-peak hours. The hours are empty for a 422."""
    zone = ZoneInfo(tz)
    start, end = to_utc(plug_in_at, zone), to_utc(ready_by, zone)
    if start is None or end is None or end < start or end - start > MAX_WINDOW:
        return 422, "", ""

    off_peak_minutes = 0
    minute = start
    while minute < end:
        if period(minute.astimezone(zone)) == "off_peak":
            off_peak_minutes += 1
        minute += MINUTE
    return 201, f"{(end - start) / HOUR:.2f}", f"{off_peak_minutes / 60:.2f}"


# --- The cases ---


class Cases:
    """Collects rows and numbers them within each case_id prefix."""

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self._counts: dict[str, int] = {}

    def add(
        self, prefix: str, family: str, description: str, tz: str, start: datetime, end: datetime
    ) -> None:
        number = self._counts[prefix] = self._counts.get(prefix, 0) + 1
        status, window_hours, off_peak_hours = expect(tz, start, end)
        values = [
            f"{prefix}-{number:02d}",
            family,
            description,
            tz,
            start.isoformat(),
            end.isoformat(),
            status,
            window_hours,
            off_peak_hours,
        ]
        self.rows.append(dict(zip(COLUMNS, values, strict=True)))


def at(day: date, clock: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock))


def add_months(day: date, months: int) -> date:
    """Same day of a later month, or that month's last day if it is shorter."""

    def first_of(index: int) -> date:
        return date(index // 12, index % 12 + 1, 1)

    index = day.year * 12 + day.month - 1 + months
    last_day = (first_of(index + 1) - DAY).day
    return first_of(index).replace(day=min(day.day, last_day))


def offset_changes(tz: str, first: date, last: date) -> list[tuple[datetime, datetime]]:
    """UTC-offset changes from first up to last, as (old clock, new clock) at that instant."""
    zone = ZoneInfo(tz)

    def clock(instant: datetime) -> datetime:
        return instant.astimezone(zone).replace(tzinfo=None)

    changes = []
    instant = at(first, "00:00").replace(tzinfo=zone).astimezone(timezone.utc)
    end = at(last, "00:00").replace(tzinfo=zone).astimezone(timezone.utc)
    while instant < end:
        following = instant + HOUR
        # An hour of real time moves the clock by one hour, unless the offset changed.
        old_clock, new_clock = clock(instant) + HOUR, clock(following)
        if old_clock != new_clock:
            changes.append((old_clock, new_clock))
        instant = following
    return changes


def build_cases(first: date, months: int) -> tuple[list[dict], list[str]]:
    """All rows, plus notes about cases that could not be generated."""
    cases = Cases()
    notes = []
    last = add_months(first, months)

    # 1. DST
    toronto_fall_back = None
    for tz, code in DST_ZONES.items():
        changes = offset_changes(tz, first, last)
        if not changes:
            notes.append(f"{tz} has no UTC-offset change from {first} to {last}: no dst cases.")
        for old_clock, new_clock in changes:
            fall_back = new_clock < old_clock
            name = "fall-back" if fall_back else "spring-forward"
            day = new_clock.date()
            if fall_back and tz == TORONTO and toronto_fall_back is None:
                toronto_fall_back = day
            # The repeated or missing hour lies between the two clock readings.
            inside = min(old_clock, new_clock) + abs(new_clock - old_clock) / 2
            hour_name = "repeated" if fall_back else "missing"
            prefix = f"DST-{code}"
            cases.add(prefix, "dst", f"Overnight across {name}", tz,
                      at(day - DAY, "19:00"), at(day, "07:00"))
            cases.add(prefix, "dst", f"Starts inside the {hour_name} hour of {name}", tz,
                      inside, at(day, "07:00"))
            cases.add(prefix, "dst", f"Noon to noon across {name}", tz,
                      at(day - DAY, "12:00"), at(day, "12:00"))

    # 2. Price boundaries
    tuesday = first + DAY * ((1 - first.weekday()) % 7)
    for start, end, boundary in [
        ("06:30", "07:30", "off_peak to on_peak at 07:00"),
        ("10:30", "11:30", "on_peak to mid_peak at 11:00"),
        ("16:30", "17:30", "mid_peak to on_peak at 17:00"),
        ("18:30", "19:30", "on_peak to off_peak at 19:00"),
        ("18:59", "19:01", "One minute each side of 19:00"),
    ]:
        cases.add("TOU", "tou", boundary, TORONTO, at(tuesday, start), at(tuesday, end))

    # 3. Holidays and weekends
    saturday = tuesday + DAY * 4
    christmas, new_year, family_day = date(2026, 12, 25), date(2027, 1, 1), date(2027, 2, 15)
    for description, start, end in [
        ("Saturday daytime", at(saturday, "07:00"), at(saturday, "19:00")),
        ("Christmas Day daytime", at(christmas, "07:00"), at(christmas, "19:00")),
        ("New Year's Eve overnight", at(new_year - DAY, "19:00"), at(new_year, "07:00")),
        ("24 hours into the 2027-02-15 holiday", at(family_day - DAY, "19:00"),
         at(family_day, "19:00")),
        # A Friday, so these hours are off_peak only because of the holiday.
        ("New Year's Day daytime", at(new_year, "07:00"), at(new_year, "19:00")),
    ]:
        cases.add("HOL", "holiday", description, TORONTO, start, end)

    # 4. Other zones
    if toronto_fall_back is None:
        notes.append(f"No Toronto fall-back from {first} to {last}: no zone cases for that night.")
    else:
        for tz, code in OTHER_ZONES.items():
            cases.add(f"ZONE-{code}", "zone", "Night of the Toronto fall-back; no change here", tz,
                      at(toronto_fall_back - DAY, "19:00"), at(toronto_fall_back, "07:00"))
    # No off_peak hours on the local clock, but some if the API classifies in UTC or Toronto time.
    for tz in ("Asia/Dubai", "Asia/Kolkata"):
        cases.add(f"ZONE-{OTHER_ZONES[tz]}", "zone", "Weekday daytime on the local clock", tz,
                  at(tuesday, "09:00"), at(tuesday, "15:00"))

    # 5. Calendar
    leap_day = date(2028, 2, 29)
    cases.add("CAL", "calendar", "Overnight into the leap day", TORONTO,
              at(leap_day - DAY, "19:00"), at(leap_day, "07:00"))
    cases.add("CAL", "calendar", "Overnight out of the leap day", TORONTO,
              at(leap_day, "19:00"), at(leap_day + DAY, "07:00"))

    # 6. Validation. Midweek, so no offset change can alter the 49 hours.
    cases.add("VAL", "validation", "49 hours is over the 48-hour limit", TORONTO,
              at(tuesday, "07:00"), at(tuesday + DAY * 2, "08:00"))
    cases.add("VAL", "validation", "Reversed: ends before it starts", TORONTO,
              at(tuesday, "19:00"), at(tuesday, "07:00"))

    return cases.rows, notes


# --- Output ---


def write_csv(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def print_table(rows: list[dict]) -> None:
    short = {"expected_status": "status", "expected_window_hours": "window_h",
             "expected_off_peak_hours": "off_peak_h"}
    table = [[short.get(column, column) for column in COLUMNS]]
    table += [[str(row[column]) or "-" for column in COLUMNS] for row in rows]
    widths = [max(len(line[i]) for line in table) for i in range(len(COLUMNS))]
    table.insert(1, ["-" * width for width in widths])
    for line in table:
        print("  ".join(cell.ljust(width) for cell, width in zip(line, widths)).rstrip())


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m offpeak.time_edges",
        description="Generate charging-window test cases with expected answers.",
    )
    parser.add_argument("--from", dest="first", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        default=date(date.today().year, 1, 1),
                        help="first day to scan (default: January 1 of this year)")
    parser.add_argument("--months", type=int, default=18, help="months to scan (default: 18)")
    parser.add_argument("--out", default="bruno/data/time_edges.csv",
                        help="CSV file to write (default: %(default)s)")
    args = parser.parse_args()
    if args.months < 1:
        parser.error("--months must be at least 1")

    try:
        rows, notes = build_cases(args.first, args.months)
    except ZoneInfoNotFoundError as error:
        parser.exit(1, f"{error}\nThis Python has no time zone database. "
                       "On Windows, install one with: python -m pip install tzdata\n")
    write_csv(rows, args.out)
    print_table(rows)
    for note in notes:
        print(f"\nNote: {note}")
    print(f"\n{len(rows)} rows written to {args.out}")


if __name__ == "__main__":
    main()
