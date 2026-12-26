# Manual test cases
| ID | Title | Steps | Expected result |
|---|---|---|---|
| MT-01 | Dispatcher can log in | Open /dashboard. Enter dispatcher / dispatcher123. Click Log in. | Name and role "dispatcher" shown. Vehicles table has 12 rows. |
| MT-02 | Wrong password is rejected | Enter dispatcher / wrong. Click Log in. | Red message "Invalid username or password". No data shown. |
| MT-03 | Viewer cannot plan a charge | Log in as viewer / viewer123. Plan panel: Bus 01, defaults. Click Plan charge. | Red message "Dispatcher role required". No plan created. |
| MT-04 | Weekday prices follow Ontario winter TOU | Zone America/Toronto. Prices date 2026-11-17. | 07:00-10:00 and 17:00-18:00 on-peak 18.9; 11:00-16:00 mid-peak 14.6; 19:00-06:00 off-peak 9.1. |
| MT-05 | Prices on the fall-back day | Prices date 2026-11-01. | 25 rows. All off-peak (Sunday). 01:00 appears twice, offsets -04:00 then -05:00. |
| MT-06 | Prices on the spring-forward day | Prices date 2027-03-14. | 23 rows. No 02:00 row. |
| MT-07 | Chart and table agree in every zone | For each zone in the dropdown, compare the first chart bar label with the first table row's local start. | They match in every zone. |
| MT-08 | Plan a normal overnight charge | Bus 01, 2026-11-17 19:00 to 2026-11-18 07:00, target 90. Plan charge. | Window 12 h, off-peak 12 h, all slots off-peak, total cost = sum of slot kWh x price. |
| MT-09 | Plan across the fall-back night | Bus 01, 2026-10-31 19:00 to 2026-11-01 07:00, target 90. | Window 13 h. No repeated slot times. |
| MT-10 | Reject a plan that ends before it starts | Ready by earlier than plug in. Plan charge. | Red 422 message explaining the window. |
| MT-11 | Expired session | Log in. Wait 16 minutes. Plan charge. | The page renews the session with the refresh token and the plan succeeds without asking you to log in again. (In Swagger, the same expired token gets a 401.) |
| MT-12 | Driver app login and vehicle list | Open the app on the emulator. Log in as dispatcher. | 12 vehicles listed with charge %. |
| MT-13 | Driver app plans the DST night | In the app open Bus 01, choose "DST night (Oct 31)", Plan. | Window 13 h. |