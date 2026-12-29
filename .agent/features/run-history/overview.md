# Run history

> Every snapshot tag that is not a type tag names an "app"; the server turns snapshots and status lines into one list of runs per app, newest first, with what restic recorded about each run.

## Source files

- `src/server.py` — `type_tags`, `runs_by_app`, `duration`, `parse_time`, `norm_time`, `Handler.overview`, the `/api/repos/<repo>/apps/<app>` route
- `src/index.html` — `openApp`, `renderRuns`

## Configuration used

- `repos[].typeTags` — map of type tag → run type (default `{"COMPLETE": "complete", "INCREMENTAL": "incremental"}`)

## Requirements

1. The server shall treat every tag of a snapshot that is a key of `typeTags` as a type tag and every other tag as an app.
2. If a snapshot carries no app tag, then the server shall list it under the app `(untagged)`.
3. If a snapshot carries several app tags, then the server shall list a run for it under each of them.
4. The server shall set a snapshot run's `type` to the `typeTags` value of the snapshot's first type tag, or to the merged status line's type (status-lines requirement 6) when it has none, or null.
5. Each run shall carry `time` (UTC, `YYYY-MM-DDTHH:MM:SSZ`), `snapshot` (full id or null), `short`, `type`, `status`, `exit`, `paths`, `host`, `tags`, `dataAdded`, `filesNew`, `filesChanged`, `filesTotal`, `bytesTotal`, `duration`, `forgetExit` and `message`.
6. The server shall take `dataAdded`, `filesNew`, `filesChanged`, `filesTotal` and `bytesTotal` from the snapshot's `summary` (`data_added`, `files_new`, `files_changed`, `total_files_processed`, `total_bytes_processed`), null when the snapshot has no summary.
7. The server shall compute `duration` as whole seconds from the summary's `backup_start` to `backup_end`, null when either is missing.
8. The server shall sort every app's runs by `time`, newest first.
9. The server shall answer `GET /api/repos/<repo>/apps/<app>` with `{app, health, runs}`, `health` computed with the request's window (app-health).
10. If the app has no run, then the server shall answer 404 `{"error": "unknown app"}`.
11. The overview (`GET /api/repos/<repo>`) shall list apps sorted case-insensitively by name, each with `app`, `health`, `last` (its newest run), `lastOk` (time of its newest `ok` run or null), `recent` (statuses of its newest `window` runs), `count` (runs with a snapshot), `complete` and `incremental` (runs with a snapshot of each type) and `failures` (runs whose status is not `ok`).
12. The overview shall also carry `id`, `name`, `window`, `refreshedAt`, `error` and `snapshots` (the number of snapshots in the repo's last list).
13. When the viewer opens an app, the dashboard shall show its runs in the selected order (requirement 16), each with its date in the browser's locale, its relative age, a type badge when it has a type (Complete, Incremental, or the type as written), an OK, Partial or Failed badge, the short id or "no snapshot", and, when present, data added, files total/new/changed, bytes processed, duration, a forget failure, the message, and the exit code of a run that is not ok.
14. If a run has a snapshot, then the dashboard shall show a Browse button that opens the snapshot browser on the run's only path, or on `/` when it has several.
15. Above the runs, the dashboard shall offer a type filter (All, Incremental, Complete) that shows only the runs whose `type` is the selected one, so runs without a type appear only under All, and shall remember the choice under `rd.runType`.
16. Above the runs, the dashboard shall offer an order control (Newest first, Oldest first) that lists the runs by `time` in that direction, and shall remember the choice under `rd.runOrder`.
17. The dashboard shall show how many runs the filter leaves out of the app's total ("N of M runs"), and "No runs of this type." when it leaves none.

## HTTP API

| Method | Path | Answer |
|--------|------|--------|
| GET | `/api/repos/<repo>[?window=N]` | `{ id, name, window, refreshedAt, error, snapshots, apps: [...] }` |
| GET | `/api/repos/<repo>/apps/<app>[?window=N]` | `{ app, health, runs: [...] }` |

## Tests covering this

- `selftest.py` — "apps are the non-type tags plus (untagged) and status-only apps", "(untagged) app reachable": requirements 1–2
- `selftest.py` — "app-a counts 1 complete + 4 incremental, forgotten status line dropped", "app-a recent statuses": requirement 11
- `selftest.py` — "app-a history has 5 runs", "runs newest first", "run types from type tags", "summary fields present": requirements 4–9
- `selftest.py` — "unknown app -> 404": requirement 10
- Requirements 13–17 (the dialog) are checked by hand in a browser, at desktop and phone widths (README → Development).

## Non-goals

- Statistics across apps or over time (charts, sizes per day).
- Showing snapshots of hosts or paths separately: the app tag is the only grouping.
- `duration`, sizes and file counts for snapshots written by restic before 0.17, which records no `summary`.
