"""Time-of-use tariff rules (Ontario winter TOU) and the shared time helpers."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query

from . import bugs
from .data import DEPOT_TZ

PRICES_CENTS_PER_KWH = {"off_peak": 9.1, "mid_peak": 14.6, "on_peak": 18.9}
HOLIDAYS = {date(2026, 12, 25), date(2027, 1, 1), date(2027, 2, 15), date(2027, 3, 26)}


# ---------- time helpers ----------

def load_zone(name: str) -> ZoneInfo:
    """Return the ZoneInfo for `name`, or raise 422 if it is not a known time zone."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise HTTPException(status_code=422, detail=f"Unknown time zone: {name}")


def as_utc(value: datetime) -> datetime:
    """Treat a naive datetime as UTC; convert an aware one to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def utc_z(value: datetime) -> str:
    """Format as UTC ISO 8601 ending in Z, e.g. 2026-11-10T05:00:00Z."""
    return as_utc(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_day_bounds_utc(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """UTC instants of local midnight at the start of `day` and of the next day."""
    start = datetime.combine(day, time(0), tzinfo=zone).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=zone).astimezone(timezone.utc)
    return start, end


# ---------- tariff rules ----------

def period_for(local_dt: datetime) -> str:
    """TOU period for a local wall-clock time. Used by tariffs, schedules and summary."""
    if local_dt.weekday() >= 5 or local_dt.date() in HOLIDAYS:
        return "off_peak"

    clock = local_dt.time()  # wall-clock time, no tz
    if bugs.is_on("tou_boundary"):  # PLANTED DEFECT: tou_boundary — evening boundary uses > instead of >=, so 19:00 is on_peak
        evening_off_peak = clock > time(19)
    else:
        evening_off_peak = clock >= time(19)

    if evening_off_peak or clock < time(7):
        return "off_peak"
    if time(11) <= clock < time(17):
        return "mid_peak"
    return "on_peak"


def price_for(period: str) -> float:
    return PRICES_CENTS_PER_KWH[period]


router = APIRouter(tags=["tariffs"])


@router.get("/tariffs")
def get_tariffs(day: date = Query(..., alias="date"), tz: str = DEPOT_TZ) -> list[dict]:
    """One entry per real hour of the local date (23, 24 or 25 on DST days)."""
    zone = load_zone(tz)
    start, end = local_day_bounds_utc(day, zone)
    entries = []
    hour_utc = start
    while hour_utc < end:
        local = hour_utc.astimezone(zone)
        period = period_for(local)
        entries.append(
            {
                "start_local": local.isoformat(),
                "start_utc": utc_z(hour_utc),
                "period": period,
                "price_cents_per_kwh": price_for(period),
            }
        )
        hour_utc += timedelta(hours=1)
    return entries
