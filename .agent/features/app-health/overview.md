# App health

> Each app gets one colour summarising its newest runs, so a failing or forgotten backup stands out at a glance.

## Source files

- `src/server.py` — `health`, `window_param`
- `src/index.html` — `LABEL`, the `.dot` and `.card` colour classes, the summary counts

## Configuration used

- `window` — how many newest runs count (default 5, clamped to 1–100)
- `staleDays` — age after which the newest run counts as failed (default 8; 0 or less disables the rule)
- `?window=N` — per-request override of `window`

## Requirements

1. If an app has no run, then its health shall be `unknown`.
2. If an app's newest run is not `ok`, then its health shall be `red`.
3. If `staleDays` is greater than 0 and an app's newest run is older than `staleDays` days, then its health shall be `red`.
4. If neither 2 nor 3 applies and any of the app's newest `window` runs is not `ok`, then its health shall be `orange`.
5. If none of 1–4 applies, then the app's health shall be `green`.
6. When a request carries `?window=N`, the server shall use N clamped to 1–100 instead of the configured `window`.
7. If `?window=` is not an integer, then the server shall answer 400 `{"error": "window must be an integer"}`.
8. The dashboard shall show green as "Healthy", orange as "Recent failure", red as "Failing or stale" and unknown as "No runs", with a grey dot for unknown.
9. While an app is red, its dot shall pulse.
10. The repo overview (`GET /api/repos/<id>`) shall carry `counts`, the number of apps per health (`green`, `orange`, `red`, `unknown`, each present even when 0), computed with the same window as the apps, so a status widget can show them without counting.

## Tests covering this

- `selftest.py` — "health app-a = green", "health app-c = orange", "health app-b = red", "health nextcloud = red", "health app-e = red": requirements 2, 4, 5
- `selftest.py` — "health app-d = red": requirement 3 (one run 30 days old, `staleDays` 8)
- `selftest.py` — "window=2 turns app-c green", "window clamped to 100", "non-integer window -> 400": requirements 6–7
- `selftest.py` — "counts match the apps\' health": requirement 10

## Non-goals

- Per-app windows or stale thresholds: both are per dashboard (and the window per viewer).
- Notifications or alerts: the colour is only shown, never sent.
