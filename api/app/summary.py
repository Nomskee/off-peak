"""Daily summary for one vehicle: energy, cost and peak power over one local day."""

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Query

from . import bugs
from .data import DEPOT_TZ, get_vehicle
from .energy import integrate
from .tariffs import load_zone, local_day_bounds_utc, period_for, price_for
from .telemetry import generate_readings

router = APIRouter(tags=["summary"])


@router.get("/summary/daily")
def daily_summary(vehicle_id: str, day: date = Query(..., alias="date"), tz: str = DEPOT_TZ) -> dict:
    vehicle = get_vehicle(vehicle_id)
    zone = load_zone(tz)

    if bugs.is_on("utc_day"):  # PLANTED DEFECT: utc_day — uses the UTC day (00:00Z to 00:00Z) instead of the local day
        start = datetime.combine(day, time(0), tzinfo=timezone.utc)
        end = start + timedelta(days=1)
    else:
        start, end = local_day_bounds_utc(day, zone)

    readings = generate_readings(vehicle, start, end)
    result = integrate(readings)
    cost = sum(seg.kwh * price_for(period_for(seg.start.astimezone(zone))) for seg in result.segments)

    return {
        "vehicle_id": vehicle_id,
        "date": day.isoformat(),
        "tz": tz,
        "energy_kwh": round(result.kwh, 3),
        "cost_cents": round(cost, 2),
        "peak_kw": max((r.power_kw for r in readings), default=0.0),
    }
