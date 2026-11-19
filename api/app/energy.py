"""Energy delivered to a vehicle, integrated from telemetry power readings."""

import asyncio
from dataclasses import dataclass
from datetime import datetime

from fastapi import APIRouter, Query

from . import bugs
from .data import get_vehicle
from .tariffs import utc_z
from .telemetry import Reading, generate_readings, validate_window


@dataclass(frozen=True)
class EnergySegment:
    start: datetime  # UTC instant the segment begins
    kwh: float


@dataclass(frozen=True)
class EnergyResult:
    kwh: float
    readings_used: int
    segments: list[EnergySegment]


def integrate(readings: list[Reading]) -> EnergyResult:
    """Energy from power readings. Used by /energy and /summary/daily.

    Correct method: drop duplicate timestamps, sort, then trapezoid rule over consecutive pairs.
    """
    if bugs.is_on("energy_gap"):  # PLANTED DEFECT: energy_gap — every reading (duplicates included) counts as a full 5-minute block, gaps ignored
        segments = [EnergySegment(r.timestamp, r.power_kw * 5 / 60) for r in readings]
        return EnergyResult(sum(s.kwh for s in segments), len(readings), segments)

    unique = sorted({r.timestamp: r for r in readings}.values(), key=lambda r: r.timestamp)
    segments = []
    for first, second in zip(unique, unique[1:]):
        hours = (second.timestamp - first.timestamp).total_seconds() / 3600
        segments.append(EnergySegment(first.timestamp, (first.power_kw + second.power_kw) / 2 * hours))
    return EnergyResult(sum(s.kwh for s in segments), len(unique), segments)


router = APIRouter(tags=["energy"])


@router.get("/energy/{vehicle_id}")
async def get_energy(
    vehicle_id: str,
    start: datetime = Query(..., description="UTC, e.g. 2026-11-10T00:00:00Z"),
    end: datetime = Query(..., description="UTC, at most 7 days after start"),
) -> dict:
    vehicle = get_vehicle(vehicle_id)
    start, end = validate_window(start, end)
    result = integrate(generate_readings(vehicle, start, end))

    if bugs.is_on("slow_energy"):  # PLANTED DEFECT: slow_energy — adds 150 ms to every energy response
        await asyncio.sleep(0.15)

    return {
        "vehicle_id": vehicle_id,
        "start": utc_z(start),
        "end": utc_z(end),
        "energy_kwh": round(result.kwh, 3),
        "readings_used": result.readings_used,
    }
