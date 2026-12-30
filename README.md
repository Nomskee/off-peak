# Off-Peak

Off-Peak: release confidence for EV charging software — a QA automation project built around a mock EV depot API.

## Status

Done:

- [x] Mock API with planted defects ([api/](api/README.md))
- [x] Web dashboard
- [x] Manual test cases written ([docs/test-cases.md](docs/test-cases.md))
- [x] Bruno regression suite ([bruno/](bruno))
- [x] Time-edge generator ([offpeak/time_edges.py](offpeak/time_edges.py))

In progress:

- [ ] Manual test runs and exploratory sessions
- [ ] Locust + Prometheus + Grafana
- [ ] Performance gate
- [ ] Jenkins pipeline
- [ ] Slack release digest
- [ ] Maestro mobile flows
- [ ] Xray

## How to run

### API and dashboard

You need Docker. From the repo root:

```bash
docker compose up -d --build api
```

Then open:

- API docs: http://localhost:8000/docs
- Dashboard: http://localhost:8000/dashboard

The test logins are in [api/README.md](api/README.md#users).

### Bruno tests

You need Node.js and the Bruno CLI (`npm install -g @usebruno/cli`). With the API running, start in the `bruno` folder:

```bash
cd bruno
```

Run the regression suite:

```bash
bru run -r --env local
```

Run the time-edge cases, once per row of the CSV:

```bash
bru run 60-time-edges --env local --csv-file-path data/time_edges.csv
```

The regression run skips the two `60-time-edges` requests, because they need the CSV.

### Time-edge generator

The generator writes daylight-saving, price-boundary, holiday and time-zone cases, with expected answers, to `bruno/data/time_edges.csv`. It needs Python 3.12 or later, plus the `tzdata` package on Windows. From the repo root:

```bash
python -m offpeak.time_edges --from 2026-10-01
```

## Planted defects

Defects are deliberately planted in the API behind switches in [api/bugs.env](api/bugs.env), so the tests have something real to catch. Most are switched on by default, so failing tests are expected. For an API without them, set `BUGS=` (empty) in that file and run the `docker compose` command again.
