# Status lines

> restic records nothing about a backup that failed, so a backup script may append one JSON line per run to `<statusDir>/<app>.jsonl`. This file is the public contract for those lines and for how the server merges them with snapshots.

## Source files

- `src/server.py` — `read_status`, `exit_code`, `status_of`, `rec_snapshot`, `rec_type`, `runs_by_app`

## Configuration used

- `repos[].statusDir` — directory of the repo's status files (optional; without it no status line is read)

## The line format

One JSON object per line, UTF-8, appended after every run:

| Field | Type | Meaning |
|-------|------|---------|
| `app` | string | the app tag the run backed up |
| `type` | string | the run's type tag, for example `COMPLETE` or `INCREMENTAL` |
| `exit` | integer | the exit code of `restic backup`: 0 ok, 3 partial, anything else failed |
| `forget_exit` | integer | the exit code of the retention step, 0 when it succeeded or did not run |
| `snapshot` | string or null | the id (full or a prefix such as the 8-character short id) of the snapshot the run created, null when it created none |
| `started`, `finished` | string | UTC times as `YYYY-MM-DDTHH:MM:SSZ` |
| `host` | string | the host the run ran on |
| `message` | string | a human-readable error, empty when none |

## Requirements

1. The server shall read every file ending in `.jsonl` in `statusDir`, line by line, on every overview and run-history request.
2. If a line is not valid JSON or not a JSON object, then the server shall skip it.
3. The server shall file a line under its `app` field, or under the file name without `.jsonl` when `app` is missing or empty.
4. When a line's `snapshot` is a prefix of the full id of a snapshot carrying that line's app tag, the server shall merge the line into that snapshot's run, each line merging into at most one run.
5. When a line is merged, the run's `exit` shall be the line's integer `exit` (0 when missing or not an integer), and its status `ok` for exit 0, `partial` for exit 3 and `failed` for any other exit.
6. When a line is merged, the run shall take `forget_exit` as `forgetExit` and `message`, and take the line's `type` lower-cased if the snapshot carries no type tag.
7. If a snapshot has no merged line, then its run shall have status `ok` and exit 0.
8. If a line has no `snapshot`, then the server shall add a run with status `failed`, no snapshot, time `finished` (else `started`), type `type` lower-cased, the line's integer `exit` (null otherwise), `forget_exit`, `message` and `host`.
9. If a line has no `snapshot` and neither `finished` nor `started` parses as a time, then the server shall drop it.
10. If a line names a snapshot that matches no current snapshot of its app (for example one forgotten by retention), then the server shall drop it.
11. The server shall accept `started` and `finished` with or without fractional seconds and with `Z` or a numeric offset, and shall treat a time without an offset as UTC.

## Example writer

A POSIX sh backup script that appends its line (paths are an example):

```sh
APP=nextcloud TYPE=INCREMENTAL
STARTED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
restic backup --json --tag "$APP" --tag "$TYPE" /srv/nextcloud > /tmp/backup.json 2> /tmp/backup.err
EXIT=$?
SNAP=$(sed -n 's/.*"snapshot_id":"\([0-9a-f]*\)".*/\1/p' /tmp/backup.json | tail -n 1)
restic forget --tag "$APP" --keep-daily 7 --keep-weekly 4 > /dev/null 2>&1
FORGET=$?
MSG=$(sed -n 's/.*"message":"\([^"\\]*\).*/\1/p' /tmp/backup.err | tail -n 1 | cut -c1-300)
[ "$EXIT" -eq 0 ] && MSG=""
printf '{"app":"%s","type":"%s","exit":%d,"forget_exit":%d,"snapshot":%s,"started":"%s","finished":"%s","host":"%s","message":"%s"}\n' \
  "$APP" "$TYPE" "$EXIT" "$FORGET" "$( [ -n "$SNAP" ] && printf '"%s"' "$SNAP" || printf null )" \
  "$STARTED" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(hostname)" "$MSG" >> "/status/$APP.jsonl"
```

## Tests covering this

- `selftest.py` — "app-c partial run merged by full id", "nextcloud partial run merged by short id": requirements 4–5
- `selftest.py` — "forget failure carried over": requirement 6
- `selftest.py` — "app-b newest run is a failed run without snapshot", "failed run message and exit": requirement 8
- `selftest.py` — "app-e: one placeable failed run": requirements 2, 3, 8 and 9 (a non-JSON line and a line without times are dropped)
- `selftest.py` — "app-a counts 1 complete + 4 incremental, forgotten status line dropped": requirement 10

## Non-goals

- Writing status lines: the backup script owns them; the dashboard only reads them.
- Rotating or pruning status files.
- Reporting a run that left neither a snapshot nor a status line.
