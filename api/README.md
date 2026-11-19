# Off-Peak mock EV depot API

A mock API for one depot ("Ottawa Depot", time zone `America/Toronto`) with 12 vehicles and 6 chargers.

## Run

```bash
docker compose up -d --build api
```

The API listens on http://localhost:8000. Interactive docs are at http://localhost:8000/docs (use **Authorize** to log in).

## Users

| Username   | Password      | Role       |
|------------|---------------|------------|
| dispatcher | dispatcher123 | dispatcher |
| viewer     | viewer123     | viewer     |

## Endpoints

### Public

| Method | Path          | Description |
|--------|---------------|-------------|
| GET    | `/health`     | Service status and version. |
| POST   | `/auth/token` | Log in with `username` and `password` (JSON or form-encoded). Returns an access token (15 min) and a refresh token (24 h). |
| POST   | `/auth/refresh` | Exchange `{"refresh_token": "..."}` for a new access token. |
| GET    | `/dashboard`  | Dashboard page. |
| GET    | `/metrics`    | Prometheus metrics. |

### Authenticated (`Authorization: Bearer <access_token>`)

| Method | Path | Description |
|--------|------|-------------|
| GET  | `/api/v1/vehicles` | All vehicles. |
| GET  | `/api/v1/vehicles/{id}` | One vehicle (404 if unknown). |
| GET  | `/api/v1/chargers` | All chargers. |
| GET  | `/api/v1/tariffs?date=YYYY-MM-DD&tz=America/Toronto` | One time-of-use tariff entry per real hour of the local date (23, 24 or 25 entries). |
| GET  | `/api/v1/telemetry/{vehicle_id}?start=...&end=...` | 5-minute power and state-of-charge readings. `start`/`end` are UTC ISO 8601 (e.g. `2026-11-10T00:00:00Z`), at most 7 days apart. |
| GET  | `/api/v1/energy/{vehicle_id}?start=...&end=...` | Energy delivered in the window (kWh), integrated from telemetry. |
| POST | `/api/v1/schedules` | Create a charging schedule (dispatcher role only). Returns 201. |
| GET  | `/api/v1/schedules/{id}` | A stored schedule (404 if unknown). |
| GET  | `/api/v1/summary/daily?vehicle_id=...&date=YYYY-MM-DD&tz=America/Toronto` | Energy, cost and peak power for one local day. |
| GET  | `/api/v1/ui-config` | Settings the dashboard reads after login. |

### Creating a schedule

```json
{
  "vehicle_id": "bus-01",
  "plug_in_at": "2026-10-31T19:00:00",
  "ready_by": "2026-11-01T07:00:00",
  "tz": "America/Toronto",
  "target_soc_pct": 90
}
```

`plug_in_at` and `ready_by` are local wall-clock times in `tz`, without a UTC offset. The window must be at most 48 hours. The schedule fills the cheapest hourly slots first.

## Time format

UTC values end in `Z`. Local values carry their UTC offset (e.g. `2026-11-01T01:00:00-04:00`).

## Tariff rules

Ontario winter time-of-use, applied to the local clock:

| Period   | Weekday hours        | Price (¢/kWh) |
|----------|----------------------|---------------|
| on_peak  | 07:00–11:00, 17:00–19:00 | 18.9 |
| mid_peak | 11:00–17:00          | 14.6 |
| off_peak | 19:00–07:00          | 9.1 |

Weekends and the holidays 2026-12-25, 2027-01-01, 2027-02-15 and 2027-03-26 are off_peak all day.
