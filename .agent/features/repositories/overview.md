# Repositories

> The dashboard watches one or more restic repositories named in a JSON config file, re-reads their snapshot lists in the background, and can never write to any of them.

## Source files

- `src/server.py` — `load_config`, `restic_env`, `restic_cmd`, `restic`, `err_text`, `refresh_once`, `refresher`, `main`, the `/api/config` and `/healthz` routes
- `Dockerfile` — the pinned restic binary, `RESTIC_CACHE_DIR=/cache`, the default `CONFIG` and `PORT`

## Configuration used

- `CONFIG` — path of the JSON config file (default `/config/config.json`)
- `HOST`, `PORT` — listen address (defaults `0.0.0.0`, `8080`)
- `RESTIC_BIN` — restic executable (default `restic`); `WEB_DIR` — directory holding `index.html` (default: the directory of `server.py`)
- `RESTIC_CACHE_DIR` — restic's cache directory (default `/cache` when unset)
- `window`, `staleDays`, `refreshSeconds` — top-level config keys (defaults 5, 8, 300)
- `repos[]` — `id`, `name`, `repository`, `passwordEnv`, `env`, `statusDir`, `typeTags`

## Requirements

1. When the server starts, it shall load the config file named by `CONFIG` and exit with an error if `repos` is missing or empty, if a repo lacks a non-empty string `id`, `repository` or `passwordEnv`, or if two repos share an `id`.
2. The server shall clamp `window` to the range 1–100 and `refreshSeconds` to at least 1.
3. The server shall run every restic command with `--no-lock`, as an argument list and never through a shell.
4. The server shall run restic with `RESTIC_REPOSITORY` set to the repo's `repository` and `RESTIC_PASSWORD` set to the value of the environment variable named by `passwordEnv` (empty when that variable is unset).
5. If a repo has an `env` map, then the server shall set each key as an environment variable of restic, with the value of the environment variable named by the map's value (empty when unset).
6. If `RESTIC_CACHE_DIR` is not set, then the server shall run restic with `RESTIC_CACHE_DIR=/cache`.
7. The server shall run `restic snapshots --json` for every repo in config order at startup and then every `refreshSeconds` seconds, in a background thread, and serve requests from the last list read.
8. When a snapshot read finishes, the server shall record its time as the repo's `refreshedAt`.
9. If a snapshot read fails, then the server shall keep the last good snapshot list and expose restic's error message (the `message` of its last JSON error line, else the last 500 characters of its stderr) as the repo's `error`, or the exception text when restic could not be run.
10. When a snapshot read succeeds, the server shall clear the repo's `error`.
11. The server shall expose no endpoint that changes a repository, a status file or its own configuration; every route answers `GET` only.
12. The server shall answer `GET /api/config` with `window`, `staleDays`, `refreshSeconds` and `repos` as a list of `{id, name}`, `name` defaulting to `id`.
13. The server shall answer `GET /healthz` with `200 ok`.
14. If a request names a repository id that is not configured, then the server shall answer 404 `{"error": "unknown repository"}`.
15. If a request fails with an unexpected exception, then the server shall answer 500 with the exception text as `error` and log it to stderr.
16. The server shall send `Cache-Control: no-store` and `X-Content-Type-Options: nosniff` on every response.

## HTTP API

| Method | Path | Answer |
|--------|------|--------|
| GET | `/api/config` | `{ window, staleDays, refreshSeconds, repos: [{ id, name }] }` |
| GET | `/healthz` | `ok` |

## Tests covering this

- `selftest.py` — "/api/config window and staleDays", "/api/config lists both repos, name defaults to id": requirement 12
- `selftest.py` — "a broken repository reports its read error", "main repository read, 17 snapshots": requirements 7–9
- `selftest.py` — "unknown repo -> 404": requirement 14; "/healthz": requirement 13
- `selftest.py` — "repository unchanged (no lock files, no writes)": requirements 3 and 11, with the repository made read-only and the server running as `nobody`

## Non-goals

- Authentication or authorisation: anyone who reaches the port sees every configured repo (README → Security).
- Running backups, `forget`, `prune`, `check`, unlocking or any other restic command that writes.
- Reloading the config file without a restart.
