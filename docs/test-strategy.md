# Off-Peak test strategy
## Scope
What is tested (API, web dashboard, Android driver app) and what is not (real hardware, iOS, real tariffs outside Ontario).
## Risks that drive the testing
Time zones and DST, price-period boundaries, gaps in telemetry, access control, performance under sustained load. 
## Test levels and tools
Manual and exploratory (dashboard, app), API regression (Bruno), time-edge cases (generator + Bruno), performance (Locust + Grafana), mobile UI (Maestro).
## When tests run
Feature branch: smoke. Pull request: full API + time edges + performance smoke. Main: everything + Xray. Nightly: soak test + mobile.
## Entry and exit criteria
A merge needs: no new failing tests, performance within 20% of baseline, known failures linked to a Jira bug.
## Defect handling
Every failure gets a bug with steps, evidence and root cause; fixed bugs are verified by the test that found them.