"""Off-Peak mock EV depot API: app wiring."""

from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from prometheus_fastapi_instrumentator import Instrumentator

from . import auth, data, energy, schedules, summary, tariffs, telemetry

VERSION = "1.0.0"
STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="Off-Peak EV Depot API",
    version=VERSION,
    description="Mock API for an EV bus and van depot (Ottawa Depot, America/Toronto).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)

_protected = [Depends(auth.get_current_user)]
for module in (data, tariffs, telemetry, energy, schedules, summary):
    app.include_router(module.router, prefix="/api/v1", dependencies=_protected)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "service": "offpeak-api", "version": VERSION}


@app.get("/dashboard", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "dashboard.html")


Instrumentator(excluded_handlers=["/metrics"]).instrument(app).expose(app)
