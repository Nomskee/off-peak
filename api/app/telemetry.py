"""Simulated vehicle telemetry: a deterministic 5-minute grid with gaps and duplicates.

For each grid time t, h = int(sha256(vehicle_id + "YYYY-MM-DDTHH:MM:SSZ").hexdigest(), 16).
  h % 17 == 0  -> no reading (gap)
  h % 23 == 0  -> the reading appears twice (duplicate)
Power is charger power x (0.85 + (h % 15) / 100) between 19:00 and 07:00 depot local time,
otherwise 0.5 kW auxiliary load.
"""

import copy
import hashlib
import math
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query

from . import bugs
from .data import DEPOT_TZ, charger_power_kw, get_vehicle
from .tariffs import as_utc, utc_z

STEP = timedelta(minutes=5)
MAX_WINDOW = timedelta(days=7)
AUX_LOAD_KW = 0.5
DEPOT_ZONE = ZoneInfo(DEPOT_TZ)

LEAK_BYTES_PER_CALL = 100_000
_retained_responses: list[dict] = []  # only ever grows when the "leak" defect is on


@dataclass(frozen=True)
class Reading:
    timestamp: datetime  # aware, UTC
    power_kw: float
    soc_pct: float

    def to_json(self) -> dict:
        return {"timestamp": utc_z(self.timestamp), "power_kw": self.power_kw, "soc_pct": self.soc_pct}


def validate_window(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    """Normalise to UTC and check the window. Raises 422 if invalid."""
    start, end = as_utc(start), as_utc(end)
    if end <= start:
        raise HTTPException(status_code=422, detail="end must be after start")
    if end - start > MAX_WINDOW:
        raise HTTPException(status_code=422, detail="Window must not exceed 7 days")
    return start, end


def _first_grid_time(start: datetime) -> datetime:
    """First :00, :05, :10 ... time at or after `start`."""
    grid = start.replace(minute=start.minute - start.minute % 5, second=0, microsecond=0)
    return grid if grid >= start else grid + STEP


def _reading_hash(vehicle_id: str, timestamp: datetime) -> int:
    digest = hashlib.sha256((vehicle_id + utc_z(timestamp)).encode()).hexdigest()
    return int(digest, 16)


def generate_readings(vehicle: dict, start: datetime, end: datetime) -> list[Reading]:
    """Readings in [start, end] (UTC), sorted by timestamp, including gaps and duplicates."""
    charger_kw = charger_power_kw(vehicle)
    readings: list[Reading] = []
    t = _first_grid_time(start)
    while t <= end:
        h = _reading_hash(vehicle["id"], t)
        if h % 17 != 0:
            local_hour = t.astimezone(DEPOT_ZONE).hour
            overnight = local_hour >= 19 or local_hour < 7
            power = round(charger_kw * (0.85 + (h % 15) / 100), 2) if overnight else AUX_LOAD_KW
            soc = round(20 + (h % 7001) / 100, 1)  # 20.0 - 90.0
            reading = Reading(t, power, soc)
            readings.append(reading)
            if h % 23 == 0:
                readings.append(reading)
        t += STEP
    return readings


router = APIRouter(tags=["telemetry"])


@router.get("/telemetry/{vehicle_id}")
def get_telemetry(
    vehicle_id: str,
    start: datetime = Query(..., description="UTC, e.g. 2026-11-10T00:00:00Z"),
    end: datetime = Query(..., description="UTC, at most 7 days after start"),
) -> dict:
    vehicle = get_vehicle(vehicle_id)
    start, end = validate_window(start, end)
    response = {
        "vehicle_id": vehicle_id,
        "readings": [r.to_json() for r in generate_readings(vehicle, start, end)],
    }

    if bugs.is_on("leak"):  # PLANTED DEFECT: leak — every response is deep-copied into a list that is never cleared (~100 KB per call)
        approx_size = sys.getsizeof(response["readings"]) + sum(sys.getsizeof(r) for r in response["readings"])
        copies = min(500, max(1, math.ceil(LEAK_BYTES_PER_CALL / max(approx_size, 1))))
        for _ in range(copies):
            _retained_responses.append(copy.deepcopy(response))

    return response
