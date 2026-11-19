"""Static depot data (vehicles and chargers) and their read-only endpoints."""

import random

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from . import bugs

DEPOT_NAME = "Ottawa Depot"
DEPOT_TZ = "America/Toronto"

BATTERY_KWH = {"e-bus": 350, "e-van": 75}
CHARGER_POWER_KW = {"e-bus": 150, "e-van": 50}

# (id, soc_pct, status) - fixed so every run returns the same fleet.
_FLEET = [
    ("bus-01", 42, "charging"),
    ("bus-02", 35, "idle"),
    ("bus-03", 58, "on_route"),
    ("bus-04", 27, "idle"),
    ("bus-05", 49, "on_route"),
    ("bus-06", 31, "idle"),
    ("van-01", 24, "idle"),
    ("van-02", 53, "charging"),
    ("van-03", 38, "on_route"),
    ("van-04", 60, "idle"),
    ("van-05", 20, "charging"),
    ("van-06", 45, "on_route"),
]


def _vehicle(vehicle_id: str, soc_pct: int, status: str) -> dict:
    kind = "e-bus" if vehicle_id.startswith("bus") else "e-van"
    return {
        "id": vehicle_id,
        "name": vehicle_id.replace("-", " ").title(),  # "bus-01" -> "Bus 01"
        "type": kind,
        "battery_kwh": BATTERY_KWH[kind],
        "soc_pct": soc_pct,
        "status": status,
    }


VEHICLES = {vehicle_id: _vehicle(vehicle_id, soc, status) for vehicle_id, soc, status in _FLEET}

CHARGERS = [
    {"id": "chg-1", "power_kw": 50, "status": "in_use", "vehicle_id": "van-02"},
    {"id": "chg-2", "power_kw": 50, "status": "available", "vehicle_id": None},
    {"id": "chg-3", "power_kw": 50, "status": "in_use", "vehicle_id": "van-05"},
    {"id": "chg-4", "power_kw": 50, "status": "available", "vehicle_id": None},
    {"id": "chg-5", "power_kw": 150, "status": "in_use", "vehicle_id": "bus-01"},
    {"id": "chg-6", "power_kw": 150, "status": "available", "vehicle_id": None},
]


def get_vehicle(vehicle_id: str) -> dict:
    """Return the vehicle or raise 404."""
    vehicle = VEHICLES.get(vehicle_id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    return vehicle


def charger_power_kw(vehicle: dict) -> int:
    """Charging power available to this vehicle type."""
    return CHARGER_POWER_KW[vehicle["type"]]


router = APIRouter(tags=["fleet"])


@router.get("/vehicles")
def list_vehicles() -> list[dict]:
    return list(VEHICLES.values())


@router.get("/vehicles/{vehicle_id}")
def read_vehicle(vehicle_id: str) -> dict:
    return get_vehicle(vehicle_id)


@router.get("/chargers")
def list_chargers():
    if bugs.is_on("flaky"):  # PLANTED DEFECT: flaky — about 1 call in 8 fails with a 503 at random
        if random.randint(1, 8) == 1:
            return JSONResponse(status_code=503, content={"detail": "Charger gateway timeout"})
    return CHARGERS
