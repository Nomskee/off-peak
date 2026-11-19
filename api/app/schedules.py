"""Charging schedules: fill the cheapest tariff slots between plug-in and ready-by."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from . import bugs
from .auth import get_current_user
from .data import DEPOT_TZ, VEHICLES, charger_power_kw
from .tariffs import load_zone, period_for, price_for, utc_z

MAX_WINDOW = timedelta(hours=48)

_schedules: dict[str, dict] = {}


class ScheduleRequest(BaseModel):
    vehicle_id: str
    plug_in_at: datetime = Field(description="Local time in tz, no UTC offset, e.g. 2026-10-31T19:00:00")
    ready_by: datetime = Field(description="Local time in tz, no UTC offset, e.g. 2026-11-01T07:00:00")
    tz: str = DEPOT_TZ
    target_soc_pct: float


@dataclass
class Slot:
    start_utc: datetime
    end_utc: datetime
    hours: float
    period: str
    price: float


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detail)


def _exists_locally(naive: datetime, zone: ZoneInfo) -> bool:
    """False if the wall-clock time falls in a spring-forward gap."""
    round_trip = naive.replace(tzinfo=zone).astimezone(timezone.utc).astimezone(zone)
    return round_trip.replace(tzinfo=None) == naive


def _check_local_time(value: datetime, field: str, zone: ZoneInfo) -> None:
    if value.tzinfo is not None:
        raise _unprocessable(f"{field} must be a local time without a UTC offset")
    if not _exists_locally(value, zone):
        raise _unprocessable(
            f"{field} {value.isoformat()} does not exist in {zone.key} (clocks skip it when daylight saving starts)"
        )


def _check_window(length: timedelta) -> None:
    if length <= timedelta(0):
        raise _unprocessable("ready_by must be after plug_in_at")
    if length > MAX_WINDOW:
        raise _unprocessable("Charging window must not exceed 48 hours")


def _to_utc(naive_local: datetime, zone: ZoneInfo) -> datetime:
    """Local wall-clock time to UTC. Ambiguous (fall-back) times use the first occurrence."""
    return naive_local.replace(tzinfo=zone, fold=0).astimezone(timezone.utc)


def _next_hour(value: datetime) -> datetime:
    return value.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)


def _plan_real_time(plug_in: datetime, ready_by: datetime, zone: ZoneInfo) -> tuple[float, list[Slot]]:
    """Correct method: work in UTC, slots split on UTC hour boundaries."""
    start, end = _to_utc(plug_in, zone), _to_utc(ready_by, zone)
    _check_window(end - start)
    slots = []
    t = start
    while t < end:
        slot_end = min(_next_hour(t), end)
        period = period_for(t.astimezone(zone))
        slots.append(Slot(t, slot_end, (slot_end - t).total_seconds() / 3600, period, price_for(period)))
        t = slot_end
    return (end - start).total_seconds() / 3600, slots


def _plan_naive_local(plug_in: datetime, ready_by: datetime, zone: ZoneInfo) -> tuple[float, list[Slot]]:
    """Naive method: hours counted on the local wall clock, converted to UTC only at the end."""
    _check_window(ready_by - plug_in)
    slots = []
    t = plug_in
    while t < ready_by:
        slot_end = min(_next_hour(t), ready_by)
        period = period_for(t)
        slots.append(
            Slot(_to_utc(t, zone), _to_utc(slot_end, zone), (slot_end - t).total_seconds() / 3600, period, price_for(period))
        )
        t = slot_end
    return (ready_by - plug_in).total_seconds() / 3600, slots


def _fill_cheapest(slots: list[Slot], energy_needed: float, charger_kw: float) -> list[tuple[Slot, float]]:
    """Cheapest slots first (then earliest), each up to charger power x slot hours."""
    remaining = energy_needed
    chosen = []
    for slot in sorted(slots, key=lambda s: (s.price, s.start_utc)):
        if remaining <= 1e-9:
            break
        kwh = min(charger_kw * slot.hours, remaining)
        chosen.append((slot, kwh))
        remaining -= kwh
    return sorted(chosen, key=lambda item: item[0].start_utc)


router = APIRouter(tags=["schedules"])


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
def create_schedule(body: ScheduleRequest, user: dict = Depends(get_current_user)) -> dict:
    enforce_role = True
    if bugs.is_on("role"):  # PLANTED DEFECT: role — the dispatcher-only check is skipped, so viewers can create schedules
        enforce_role = False
    if enforce_role and user["role"] != "dispatcher":
        raise HTTPException(status_code=403, detail="Dispatcher role required")

    vehicle = VEHICLES.get(body.vehicle_id)
    if vehicle is None:
        raise _unprocessable(f"Unknown vehicle: {body.vehicle_id}")
    zone = load_zone(body.tz)
    if not 1 <= body.target_soc_pct <= 100:
        raise _unprocessable("target_soc_pct must be between 1 and 100")
    _check_local_time(body.plug_in_at, "plug_in_at", zone)
    _check_local_time(body.ready_by, "ready_by", zone)

    if bugs.is_on("dst"):  # PLANTED DEFECT: dst — window and slots use naive local clock time, so DST nights get the wrong hours
        window_hours, slots = _plan_naive_local(body.plug_in_at, body.ready_by, zone)
    else:
        window_hours, slots = _plan_real_time(body.plug_in_at, body.ready_by, zone)

    energy_needed = vehicle["battery_kwh"] * max(0.0, body.target_soc_pct - vehicle["soc_pct"]) / 100
    chosen = _fill_cheapest(slots, energy_needed, charger_power_kw(vehicle))

    schedule = {
        "id": str(uuid.uuid4()),
        "vehicle_id": vehicle["id"],
        "tz": body.tz,
        "plug_in_at": _to_utc(body.plug_in_at, zone).astimezone(zone).isoformat(),
        "ready_by": _to_utc(body.ready_by, zone).astimezone(zone).isoformat(),
        "window_hours": round(window_hours, 2),
        "off_peak_hours": round(sum(s.hours for s in slots if s.period == "off_peak"), 2),
        "energy_needed_kwh": round(energy_needed, 3),
        "slots": [
            {
                "start_utc": utc_z(slot.start_utc),
                "end_utc": utc_z(slot.end_utc),
                "start_local": slot.start_utc.astimezone(zone).isoformat(),
                "end_local": slot.end_utc.astimezone(zone).isoformat(),
                "period": slot.period,
                "price_cents_per_kwh": slot.price,
                "kwh": round(kwh, 3),
            }
            for slot, kwh in chosen
        ],
        "total_cost_cents": round(sum(kwh * slot.price for slot, kwh in chosen), 2),
    }
    _schedules[schedule["id"]] = schedule
    return schedule


@router.get("/schedules/{schedule_id}")
def read_schedule(schedule_id: str) -> dict:
    schedule = _schedules.get(schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return schedule
