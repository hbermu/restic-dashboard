# Snapshot browser

> From a run, the viewer browses the snapshot one directory level at a time and downloads files or directories (`downloads.md`).

## Source files

- `src/server.py` — `HEX`, `find_snapshot`, `clean_path`, `list_dir`, `Handler.ls`, the `/api/repos/<repo>/snapshots/<id>/<action>` route
- `src/index.html` — `browse`, the breadcrumbs (`.crumbs`) and the file table (`.files`)

## Configuration used

- `?path=` — the directory to list (default `/`)

## Requirements

1. If the snapshot id in a snapshot route is not 8–64 lowercase hexadecimal characters, then the server shall answer 400 `{"error": "bad snapshot id"}`.
2. The server shall resolve the snapshot id as a prefix against the repo's last snapshot list and pass the full id to restic.
3. If the prefix matches no snapshot, then the server shall answer 404 `unknown snapshot`; if it matches several, 404 `ambiguous snapshot id`.
4. If `path` does not start with `/` or contains a NUL character, then the server shall answer 400 `{"error": "bad path"}`.
5. The server shall normalise `path` (collapse `.`, `..` and repeated slashes) before using it.
6. When `GET …/snapshots/<id>/ls?path=<dir>` is requested, the server shall run `restic ls --json <id> <dir>` and answer `{path, entries}` with the direct children of `<dir>`, each as `{name, path, type, size, mtime}`.
7. The server shall sort entries with directories first, then by name case-insensitively.
8. If `<dir>` is not `/` and restic lists no node at that path, then the server shall answer 404 `no such path in snapshot`; if the node is not a directory, 404 `not a directory`.
9. If restic fails with "no matching ID", then the server shall answer 404; on any other restic failure, 502 with restic's error message.
10. If the snapshot route names an action other than `ls` or `download`, then the server shall answer 404.
11. When the viewer opens the browser, the dashboard shall show the app, the short id and the run's date as the title, breadcrumbs from `/` to the current directory, a "Download folder (.zip)" button, and a table of entries with name, size (files only), modification time and a download button.
12. When the viewer clicks a directory or a breadcrumb, the dashboard shall list that directory.
13. When the viewer clicks Back, the dashboard shall return to the app's run history.

## HTTP API

| Method | Path | Answer |
|--------|------|--------|
| GET | `/api/repos/<repo>/snapshots/<id>/ls?path=/dir` | `{ path, entries: [{ name, path, type, size, mtime }] }` |

## Tests covering this

- `selftest.py` — "ls one level, dirs first", "ls of /": requirements 6–7
- `selftest.py` — "non-hex snapshot id -> 400", "too short snapshot id -> 400", "relative path -> 400", "NUL in path -> 400": requirements 1 and 4
- `selftest.py` — "unknown snapshot -> 404", "missing directory -> 404", "ls of a file -> 404", "unknown action -> 404": requirements 3, 8, 10

## Non-goals

- Recursive listing or searching inside a snapshot.
- Previewing file contents in the page.
- Restoring to a path on the server (`restic restore`): files only leave as downloads.
- Snapshots created after the last snapshot read: they answer 404 until the next refresh.
