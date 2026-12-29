"""Read-only web dashboard over one or more restic repositories.

Serves index.html and a small JSON API:
  GET /api/config                                      window, staleDays, refreshSeconds, repos (id + name)
  GET /api/repos/<repo>[?window=N]                     every app (tag) with its health and last run
  GET /api/repos/<repo>/apps/<app>[?window=N]          every run of that app, newest first
  GET /api/repos/<repo>/snapshots/<id>/ls?path=/dir    one directory level of a snapshot
  GET /api/repos/<repo>/snapshots/<id>/download?path=/x  a file, or a directory as a zip
  GET /healthz                                         liveness

Every restic call runs with --no-lock and without a shell, so nothing here writes to a repository.
Snapshot lists are re-read every refreshSeconds; failed runs come from optional JSON Lines status
files (<statusDir>/<app>.jsonl), because restic keeps no record of a backup that failed.
"""
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

WEB = os.environ.get("WEB_DIR", os.path.dirname(os.path.abspath(__file__)))
RESTIC = os.environ.get("RESTIC_BIN", "restic")
DEFAULT_TYPE_TAGS = {"COMPLETE": "complete", "INCREMENTAL": "incremental"}
UNTAGGED = "(untagged)"
MAX_WINDOW = 100
HEX = re.compile(r"^[0-9a-f]{8,64}$")
RESTIC_TIMEOUT = 600


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def load_config(path):
    with open(path) as f:
        cfg = json.load(f)
    repos = cfg.get("repos")
    if not isinstance(repos, list) or not repos:
        raise ValueError("config: 'repos' must be a non-empty list")
    seen = set()
    for r in repos:
        for key in ("id", "repository", "passwordEnv"):
            if not isinstance(r.get(key), str) or not r[key]:
                raise ValueError(f"config: every repo needs a non-empty string '{key}'")
        if r["id"] in seen:
            raise ValueError(f"config: duplicate repo id '{r['id']}'")
        seen.add(r["id"])
    return cfg


CONFIG = load_config(os.environ.get("CONFIG", "/config/config.json"))
WINDOW = max(1, min(MAX_WINDOW, int(CONFIG.get("window", 5))))
STALE_DAYS = float(CONFIG.get("staleDays", 8))
REFRESH = max(1, int(CONFIG.get("refreshSeconds", 300)))
REPOS = {r["id"]: r for r in CONFIG["repos"]}

state = {rid: {"snapshots": [], "error": None, "at": None} for rid in REPOS}
lock = threading.Lock()


class HTTPError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def type_tags(repo):
    return repo.get("typeTags") or DEFAULT_TYPE_TAGS


def restic_env(repo):
    env = dict(os.environ)
    env["RESTIC_REPOSITORY"] = repo["repository"]
    env["RESTIC_PASSWORD"] = os.environ.get(repo["passwordEnv"], "")
    for restic_var, source_var in (repo.get("env") or {}).items():
        env[restic_var] = os.environ.get(source_var, "")
    env.setdefault("RESTIC_CACHE_DIR", "/cache")
    return env


def restic_cmd(*args):
    return [RESTIC, "--no-lock", *args]


def restic(repo, *args):
    return subprocess.run(restic_cmd(*args), env=restic_env(repo), capture_output=True,
                          timeout=RESTIC_TIMEOUT)


def err_text(raw):
    """restic prints its errors as JSON lines when --json is on; keep only the message."""
    text = raw.decode(errors="replace").strip()
    for line in reversed(text.splitlines()):
        try:
            return json.loads(line)["message"].strip()[-500:]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return text[-500:]


def parse_time(s):
    # restic writes nanoseconds and a numeric offset; Python takes microseconds.
    s = re.sub(r"(\.\d{6})\d+", r"\1", s).replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def norm_time(s):
    try:
        return iso(parse_time(s))
    except (TypeError, ValueError, AttributeError):
        return None


def refresh_once(rid):
    p = restic(REPOS[rid], "snapshots", "--json")
    with lock:
        state[rid]["at"] = iso(datetime.now(timezone.utc))
        if p.returncode != 0:
            state[rid]["error"] = err_text(p.stderr) or f"restic exited {p.returncode}"
            log(f"[{rid}] restic snapshots failed: {state[rid]['error']}")
            return
        state[rid]["snapshots"] = json.loads(p.stdout or b"[]") or []
        state[rid]["error"] = None


def refresher():
    while True:
        for rid in REPOS:
            try:
                refresh_once(rid)
            except Exception as e:  # keep serving the last good list
                with lock:
                    state[rid]["at"] = iso(datetime.now(timezone.utc))
                    state[rid]["error"] = str(e)
                log(f"[{rid}] refresh error: {e}")
        time.sleep(REFRESH)


def read_status(repo):
    """Every status line of a repo, by app: {app: [record, ...]}."""
    out = {}
    d = repo.get("statusDir")
    if not d or not os.path.isdir(d):
        return out
    for name in sorted(os.listdir(d)):
        if not name.endswith(".jsonl"):
            continue
        try:
            f = open(os.path.join(d, name), errors="replace")
        except OSError:
            continue
        with f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(rec, dict):
                    continue
                app = rec.get("app") or name[:-len(".jsonl")]
                out.setdefault(str(app), []).append(rec)
    return out


def exit_code(rec, default):
    code = rec.get("exit")
    return code if isinstance(code, int) and not isinstance(code, bool) else default


def status_of(code):
    return "ok" if code == 0 else ("partial" if code == 3 else "failed")


def rec_snapshot(rec):
    s = rec.get("snapshot")
    return s.lower() if isinstance(s, str) and s else None


def rec_type(rec):
    t = rec.get("type")
    return t.lower() if isinstance(t, str) and t else None


def duration(summary):
    try:
        return round((parse_time(summary["backup_end"]) - parse_time(summary["backup_start"])).total_seconds())
    except (KeyError, ValueError, TypeError, AttributeError):
        return None


def runs_by_app(rid):
    """Merge snapshots and status lines into {app: [run, ...]}, newest first."""
    repo = REPOS[rid]
    types = type_tags(repo)
    with lock:
        snaps = list(state[rid]["snapshots"])
    status = read_status(repo)

    apps = {}
    used = set()
    for s in snaps:
        tags = s.get("tags") or []
        app_tags = [t for t in tags if t not in types] or [UNTAGGED]
        snap_type = next((types[t] for t in tags if t in types), None)
        summary = s.get("summary") or {}
        for app in app_tags:
            rec = None
            for r in status.get(app, []):
                sid = rec_snapshot(r)
                if sid and id(r) not in used and s["id"].startswith(sid):
                    rec = r
                    break
            if rec is not None:
                used.add(id(rec))
            code = exit_code(rec, 0) if rec is not None else 0
            rec = rec or {}
            apps.setdefault(app, []).append({
                "time": norm_time(s.get("time")),
                "snapshot": s["id"],
                "short": s.get("short_id") or s["id"][:8],
                "type": snap_type or rec_type(rec),
                "status": status_of(code),
                "exit": code,
                "paths": s.get("paths") or [],
                "host": s.get("hostname"),
                "tags": tags,
                "dataAdded": summary.get("data_added"),
                "filesNew": summary.get("files_new"),
                "filesChanged": summary.get("files_changed"),
                "filesTotal": summary.get("total_files_processed"),
                "bytesTotal": summary.get("total_bytes_processed"),
                "duration": duration(summary),
                "forgetExit": rec.get("forget_exit"),
                "message": rec.get("message"),
            })
    # Runs that left no snapshot: only the status line knows they happened.
    for app, recs in status.items():
        for r in recs:
            if id(r) in used or rec_snapshot(r):
                continue  # matched above, or its snapshot was forgotten by retention
            when = norm_time(r.get("finished")) or norm_time(r.get("started"))
            if not when:
                continue  # a run without a time cannot be placed in the history
            apps.setdefault(app, []).append({
                "time": when,
                "snapshot": None, "short": None,
                "type": rec_type(r),
                "status": "failed",
                "exit": exit_code(r, None),
                "paths": [], "host": r.get("host"), "tags": [],
                "dataAdded": None, "filesNew": None, "filesChanged": None,
                "filesTotal": None, "bytesTotal": None, "duration": None,
                "forgetExit": r.get("forget_exit"),
                "message": r.get("message"),
            })
    for runs in apps.values():
        runs.sort(key=lambda x: x["time"] or "", reverse=True)
    return apps


def health(runs, window, now=None):
    """green: the newest `window` runs are ok; orange: one of them is not;
    red: the newest is not ok or is older than staleDays; unknown: no runs."""
    if not runs:
        return "unknown"
    last = runs[0]
    if last["status"] != "ok":
        return "red"
    now = now or datetime.now(timezone.utc)
    if STALE_DAYS > 0 and last["time"]:
        if (now - parse_time(last["time"])).total_seconds() / 86400 > STALE_DAYS:
            return "red"
    if any(r["status"] != "ok" for r in runs[:window]):
        return "orange"
    return "green"


def find_snapshot(rid, sid):
    """Resolve a hex prefix against the cached snapshot list of the repo."""
    with lock:
        ids = [s["id"] for s in state[rid]["snapshots"]]
    matches = [i for i in ids if i.startswith(sid)]
    if len(matches) != 1:
        raise HTTPError(404, "unknown snapshot" if not matches else "ambiguous snapshot id")
    return matches[0]


def clean_path(raw):
    if not raw.startswith("/") or "\x00" in raw:
        raise HTTPError(400, "bad path")
    p = posixpath.normpath(raw)
    return "/" + p.lstrip("/")


def list_dir(rid, sid, path):
    """The nodes restic prints for `ls <sid> <path>`: the path itself and its direct children."""
    p = restic(REPOS[rid], "ls", "--json", sid, path)
    if p.returncode != 0:
        msg = err_text(p.stderr)
        raise HTTPError(404 if "no matching ID" in msg else 502, msg or "restic ls failed")
    nodes = []
    for line in p.stdout.splitlines():
        try:
            n = json.loads(line)
        except ValueError:
            continue
        if (n.get("struct_type") or n.get("message_type")) == "node":
            nodes.append(n)
    return nodes


def window_param(q):
    raw = q.get("window", [None])[0]
    if raw is None:
        return WINDOW
    try:
        return max(1, min(MAX_WINDOW, int(raw)))
    except ValueError:
        raise HTTPError(400, "window must be an integer")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "restic-dashboard"
    sys_version = ""

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        parts = [unquote(p) for p in u.path.strip("/").split("/") if p]
        try:
            if not parts or parts == ["index.html"]:
                return self.file("index.html", "text/html; charset=utf-8")
            if parts == ["healthz"]:
                return self.send(200, b"ok\n", "text/plain")
            if parts[0] != "api":
                return self.json(404, {"error": "not found"})
            return self.api(parts[1:], q)
        except HTTPError as e:
            return self.json(e.code, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as e:
            log(f"error on {self.path}: {e!r}")
            return self.json(500, {"error": str(e)})

    def api(self, parts, q):
        if parts == ["config"]:
            return self.json(200, {
                "window": WINDOW, "staleDays": STALE_DAYS, "refreshSeconds": REFRESH,
                "repos": [{"id": r["id"], "name": r.get("name") or r["id"]} for r in REPOS.values()],
            })
        if len(parts) < 2 or parts[0] != "repos" or parts[1] not in REPOS:
            raise HTTPError(404, "unknown repository")
        rid, rest = parts[1], parts[2:]
        if not rest:
            return self.overview(rid, window_param(q))
        if rest[0] == "apps" and len(rest) == 2:
            window = window_param(q)
            runs = runs_by_app(rid).get(rest[1])
            if runs is None:
                raise HTTPError(404, "unknown app")
            return self.json(200, {"app": rest[1], "health": health(runs, window), "runs": runs})
        if rest[0] == "snapshots" and len(rest) == 3 and rest[2] in ("ls", "download"):
            if not HEX.match(rest[1]):
                raise HTTPError(400, "bad snapshot id")
            sid = find_snapshot(rid, rest[1])
            path = clean_path(q.get("path", ["/"])[0])
            if rest[2] == "ls":
                return self.ls(rid, sid, path)
            return self.download(rid, sid, path)
        raise HTTPError(404, "not found")

    def overview(self, rid, window):
        apps = runs_by_app(rid)
        with lock:
            st = {"at": state[rid]["at"], "error": state[rid]["error"], "count": len(state[rid]["snapshots"])}
        items = []
        for app, runs in sorted(apps.items(), key=lambda kv: kv[0].lower()):
            last_ok = next((r for r in runs if r["status"] == "ok"), None)
            with_snap = [r for r in runs if r["snapshot"]]
            items.append({
                "app": app,
                "health": health(runs, window),
                "last": runs[0],
                "lastOk": last_ok["time"] if last_ok else None,
                "recent": [r["status"] for r in runs[:window]],
                "count": len(with_snap),
                "complete": sum(1 for r in with_snap if r["type"] == "complete"),
                "incremental": sum(1 for r in with_snap if r["type"] == "incremental"),
                "failures": sum(1 for r in runs if r["status"] != "ok"),
            })
        counts = {h: sum(1 for i in items if i["health"] == h) for h in ("green", "orange", "red", "unknown")}
        return self.json(200, {"id": rid, "name": REPOS[rid].get("name") or rid, "window": window,
                               "refreshedAt": st["at"], "error": st["error"],
                               "snapshots": st["count"], "counts": counts, "apps": items})

    def ls(self, rid, sid, path):
        nodes = list_dir(rid, sid, path)
        if path != "/":
            me = next((n for n in nodes if n.get("path") == path), None)
            if me is None:
                raise HTTPError(404, "no such path in snapshot")
            if me.get("type") != "dir":
                raise HTTPError(404, "not a directory")
        entries = [{"name": n["name"], "path": n["path"], "type": n.get("type"),
                    "size": n.get("size"), "mtime": n.get("mtime")}
                   for n in nodes if n.get("path") != path and posixpath.dirname(n.get("path", "")) == path]
        entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
        return self.json(200, {"path": path, "entries": entries})

    def download(self, rid, sid, path):
        if path == "/":
            is_dir = True
        else:
            node = next((n for n in list_dir(rid, sid, posixpath.dirname(path)) if n.get("path") == path), None)
            if node is None:
                raise HTTPError(404, "no such path in snapshot")
            is_dir = node.get("type") == "dir"
        args = ["dump"] + (["--archive", "zip"] if is_dir else []) + [sid, path]
        name = posixpath.basename(path) or f"snapshot-{sid[:8]}"
        if is_dir:
            name += ".zip"
        with tempfile.TemporaryFile() as errf:
            proc = subprocess.Popen(restic_cmd(*args), env=restic_env(REPOS[rid]),
                                    stdout=subprocess.PIPE, stderr=errf)
            try:
                first = proc.stdout.read(65536)
                if not first and proc.wait(timeout=RESTIC_TIMEOUT) != 0:
                    errf.seek(0)
                    raise HTTPError(502, err_text(errf.read()) or "restic dump failed")
                ascii_name = name.encode("ascii", "replace").decode().replace("?", "_").replace('"', "_")
                self.send_response(200)
                self.send_header("Content-Type", "application/zip" if is_dir else "application/octet-stream")
                self.send_header("Content-Disposition",
                                 f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}")
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                chunk = first
                while chunk:
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                    chunk = proc.stdout.read(1 << 20)
                if proc.wait(timeout=RESTIC_TIMEOUT) != 0:
                    # No terminating chunk: the client sees a truncated transfer, not a complete file.
                    errf.seek(0)
                    log(f"[{rid}] dump of {sid[:8]}:{path} failed mid-stream: {err_text(errf.read())}")
                    self.close_connection = True
                    return
                self.wfile.write(b"0\r\n\r\n")
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()

    def file(self, name, ctype):
        with open(os.path.join(WEB, name), "rb") as f:
            return self.send(200, f.read(), ctype)

    def json(self, code, obj):
        return self.send(code, json.dumps(obj).encode(), "application/json")

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        if len(args) > 1 and str(args[1])[:1] not in ("2", "3"):
            super().log_message(fmt, *args)


def main():
    threading.Thread(target=refresher, daemon=True).start()
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8080"))
    log(f"listening on {host}:{port}, repos: {', '.join(REPOS)}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
