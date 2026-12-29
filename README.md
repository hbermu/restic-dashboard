# restic-dashboard

A small, read-only web dashboard for [restic](https://restic.net) repositories. It shows every backed-up app with a health colour, the full history of its runs, and lets you browse any snapshot and download a file or a whole directory as a zip.

- **Several repositories** — local paths, SFTP, S3, B2, REST server: anything restic opens.
- **One card per app** — an "app" is a snapshot tag; snapshots without one are grouped under `(untagged)`.
- **Health at a glance** — green, orange or red over the newest runs, with a stale-backup rule.
- **Run history** — every run, newest or oldest first and filterable by type: complete or incremental, OK / Partial / Failed, data added, files new and changed, bytes processed, duration, forget failures, error messages.
- **Failed runs too** — restic keeps no record of a backup that failed, so the dashboard also reads optional [status lines](#status-lines) written by your backup script.
- **Snapshot browser** — one directory at a time, download any file, or any directory as a zip, streamed straight from `restic dump`.
- **Strictly read-only** — every restic call runs with `--no-lock`; the repository can (and should) be mounted read-only.
- **No dependencies** — Python standard library plus the restic binary, one HTML file with no external assets. Light and dark themes follow the system.

## Quick start

```sh
docker run -d --name restic-dashboard -p 8080:8080 \
  -v /srv/restic:/repos/main:ro \
  -v /srv/backup-status:/status/main:ro \
  -v "$PWD/config.json:/config/config.json:ro" \
  -e RESTIC_PASSWORD_MAIN='…' \
  ghcr.io/hbermu/restic-dashboard:main
```

with a `config.json` such as:

```json
{
  "window": 5,
  "staleDays": 8,
  "refreshSeconds": 300,
  "repos": [
    { "id": "main", "name": "Local backups", "repository": "/repos/main",
      "passwordEnv": "RESTIC_PASSWORD_MAIN", "statusDir": "/status/main" }
  ]
}
```

and open `http://localhost:8080/`. `config.example.json` has a second repository on S3.

Images are published for every commit on `main` as `ghcr.io/hbermu/restic-dashboard:<7-character commit SHA>` and `:main`, and for release tags as `:<version>`.

### Running as the repository owner

restic writes repository files with mode `0600`. The image runs as root by default, which can read them on a local mount; to avoid that, run it as the user that owns the repository:

```sh
docker run --user "$(stat -c %u /srv/restic):$(stat -c %g /srv/restic)" …
```

restic's cache lives in `/cache`, which is writable by any user. Mount a volume there to keep the cache across restarts.

## Configuration

The config file is JSON, read from `CONFIG` (default `/config/config.json`).

| Key | Default | Meaning |
|-----|---------|---------|
| `window` | `5` | How many newest runs count towards an app's colour (1–100). Each viewer can override it in the page. |
| `staleDays` | `8` | An app whose newest run is older than this many days is red. `0` disables the rule. |
| `refreshSeconds` | `300` | How often each repository's snapshot list is re-read. Status lines are read on every request. |
| `repos[]` | — | One object per repository, see below. |

Per repository:

| Key | Required | Meaning |
|-----|----------|---------|
| `id` | yes | Short identifier, used in URLs. |
| `name` | no | Display name (defaults to `id`). |
| `repository` | yes | Any restic repository URL (`/path`, `sftp:…`, `s3:…`, `b2:…`, `rest:…`). |
| `passwordEnv` | yes | Name of the environment variable holding the repository password. |
| `env` | no | Extra environment for restic: `{ "<restic variable>": "<name of the variable holding its value>" }`, e.g. `{ "AWS_ACCESS_KEY_ID": "OFFSITE_KEY_ID" }`. Secrets stay in the environment, never in the file. |
| `statusDir` | no | Directory of [status lines](#status-lines). |
| `typeTags` | no | Tags that mark the run type rather than the app. Default `{ "COMPLETE": "complete", "INCREMENTAL": "incremental" }`. |

Environment variables:

| Variable | Default | Meaning |
|----------|---------|---------|
| `CONFIG` | `/config/config.json` | Config file path. |
| `HOST` / `PORT` | `0.0.0.0` / `8080` | Listen address. |
| `RESTIC_CACHE_DIR` | `/cache` | restic's local cache. |
| `RESTIC_BIN` | `restic` | restic executable. |
| `WEB_DIR` | the directory of `server.py` | Where `index.html` is served from. |

## Health colours

Over an app's newest `window` runs:

- **green** — all of them are OK;
- **orange** — at least one is partial or failed, but the newest is OK;
- **red** — the newest is partial or failed, or older than `staleDays`;
- **grey** — no runs at all.

## Status lines

A backup that fails before writing a snapshot leaves no trace in restic. To make such runs visible, have your backup script append one JSON object per run to `<statusDir>/<app>.jsonl`:

```json
{"app":"nextcloud","type":"INCREMENTAL","exit":0,"forget_exit":0,"snapshot":"6db8161d","started":"2026-01-02T03:00:00Z","finished":"2026-01-02T03:04:12Z","host":"backup-host","message":""}
```

| Field | Meaning |
|-------|---------|
| `app` | The app tag the run backed up (defaults to the file name). |
| `type` | The run's type tag, e.g. `COMPLETE` or `INCREMENTAL`. |
| `exit` | Exit code of `restic backup`: `0` OK, `3` partial (snapshot written, some files unreadable), anything else failed. |
| `forget_exit` | Exit code of the retention step; non-zero is shown as a forget failure. |
| `snapshot` | Full or short id of the snapshot the run created; `null` or an empty string when it created none. |
| `started`, `finished` | UTC, `YYYY-MM-DDTHH:MM:SSZ`. |
| `host` | Where the run ran. |
| `message` | Error text, empty when none. |

How lines are merged:

- A line whose `snapshot` is a prefix of a snapshot id carrying that app's tag decorates that run with its exit status, forget result and message.
- A line with no `snapshot` becomes a failed run at its `finished` (or `started`) time.
- A line whose snapshot no longer exists (forgotten by retention) is dropped together with it.
- Invalid lines are skipped. The dashboard never writes or rotates these files.

A minimal POSIX sh writer:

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

The full contract is `.agent/features/status-lines/overview.md`.

## Using the page

- Switch between cards and a list, search by name, filter by colour, and pick a repository when there are several. The view and window are remembered per browser.
- Click an app for its run history; `#<repo>/<app>` links straight to it. Above the runs, show all of them or only incremental or only complete ones, newest or oldest first; both choices are remembered per browser.
- **Browse** on a run opens its snapshot; download a file, or any folder as `.zip`.
- On a phone the history and the browser open full screen.

## API

All endpoints are `GET` and return JSON unless noted.

| Path | Answer |
|------|--------|
| `/api/config` | `window`, `staleDays`, `refreshSeconds`, `repos` |
| `/api/repos/<repo>?window=N` | every app with its health, newest run and per-type counts, plus `counts` (how many apps are `green`, `orange`, `red`, `unknown`) for status widgets |
| `/api/repos/<repo>/apps/<app>?window=N` | every run of one app, newest first |
| `/api/repos/<repo>/snapshots/<id>/ls?path=/dir` | one directory level |
| `/api/repos/<repo>/snapshots/<id>/download?path=/x` | the file, or the directory as zip (streamed) |
| `/healthz` | `ok` (plain text) |

## Security

There is **no login**. Anyone who can reach the port can see every configured repository and download any file in any snapshot — which is everything you back up. Run it only on a trusted network, or behind your own authenticating reverse proxy. Within those limits it is built to be harmless: it never writes to a repository, never takes a lock, never runs restic through a shell, validates snapshot ids and paths before restic sees them, and keeps passwords and keys in environment variables only.

## Development

There is nothing to install: Python 3 standard library and restic. The self-test needs restic, so it runs in the image:

```sh
docker build -t restic-dashboard .
docker run --rm restic-dashboard python /app/selftest.py
```

It creates a throwaway repository with several apps, complete and incremental snapshots, and status lines (a failed run without a snapshot, partial runs, a forgotten snapshot), makes it read-only, starts the server as an unprivileged user and checks health colours (including the window override and the stale rule), the merge, directory listings, file and zip downloads, the 400/404 answers, and that the repository is unchanged afterwards.

The page has no automated test: run the image against a repository (Quick start) and check it in a browser at desktop and phone widths, for example with the browser's device mode.

`scripts/check-anon.sh` checks that nothing identifying an operator (IP addresses, emails, tokens, and the patterns in an untracked `.anon-patterns.local`) is committed; CI runs it before building.

Behaviour is specified in `.agent/features/` (EARS requirements, one directory per feature); `AGENTS.md` holds the rules for contributors and coding agents.

## License

MIT — see `LICENSE`.
