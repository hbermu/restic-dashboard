"""End-to-end self-test: a real restic repository, a real server, real HTTP.

Runs inside the image (it needs the restic binary):
    docker build -t restic-dashboard . && docker run --rm restic-dashboard python /app/selftest.py

It builds a throwaway repository with several apps, writes status lines next to it, makes the
repository read-only, starts the server as a subprocess (as the unprivileged user `nobody` when it
runs as root, so the read-only mode is really enforced) and checks the API. Standard library only.
"""
import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = next(p for p in (os.path.join(HERE, "server.py"), os.path.join(HERE, "src", "server.py"))
              if os.path.exists(p))
RESTIC = os.environ.get("RESTIC_BIN", "restic")
PASSWORD = "selftest-password"
NOW = datetime.now(timezone.utc).replace(microsecond=0)
FAILURES = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAILURES.append(what)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def restic(repo, *args):
    env = dict(os.environ, RESTIC_REPOSITORY=repo, RESTIC_PASSWORD=PASSWORD,
               RESTIC_CACHE_DIR=os.path.join(os.path.dirname(repo), "setup-cache"))
    p = subprocess.run([RESTIC, *args], env=env, capture_output=True)
    if p.returncode != 0:
        sys.exit(f"restic {' '.join(args)} failed: {p.stderr.decode()}")
    return p.stdout


def backup(repo, src, app, kind, when):
    """One backup run of `app`; returns the full snapshot id."""
    with open(os.path.join(src, "run.txt"), "w") as f:
        f.write(f"{app} {kind} {when.isoformat()}\n")
    tags = ["--tag", kind] + (["--tag", app] if app else [])
    out = restic(repo, "backup", "--json", "--host", "selftest", *tags,
                 "--time", when.strftime("%Y-%m-%d %H:%M:%S"), src)
    for line in reversed(out.decode().splitlines()):
        msg = json.loads(line)
        if msg.get("message_type") == "summary":
            return msg["snapshot_id"]
    sys.exit("restic backup printed no summary")


def tree_state(root):
    """Every path under root with its size and mtime: any write by the server changes it."""
    out = {}
    for d, dirs, files in os.walk(root):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.lstat(p)
            out[os.path.relpath(p, root)] = (st.st_size, st.st_mtime_ns, st.st_mode)
    return out


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(port, path):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=120) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def get_json(port, path):
    code, _, body = get(port, path)
    return code, json.loads(body)


def main():
    tmp = tempfile.mkdtemp(prefix="rd-selftest-")
    os.chmod(tmp, 0o755)
    repo = os.path.join(tmp, "repo")
    status_dir = os.path.join(tmp, "status")
    data = os.path.join(tmp, "data")
    os.makedirs(status_dir)
    restic(repo, "init")

    srcs = {}
    for app in ("app-a", "app-b", "app-c", "app-d", "nextcloud"):
        srcs[app] = os.path.join(data, app)
        os.makedirs(os.path.join(srcs[app], "sub dir"))
        with open(os.path.join(srcs[app], "config.yaml"), "w") as f:
            f.write(f"name: {app}\n")
        with open(os.path.join(srcs[app], "sub dir", "blob.bin"), "wb") as f:
            f.write(hashlib.sha256(app.encode()).digest() * 512)
    srcs["untagged"] = os.path.join(data, "untagged")
    os.makedirs(srcs["untagged"])

    days = lambda n: NOW - timedelta(days=n)
    snaps = {}
    # app-a: five healthy runs, one complete then four incremental -> green.
    snaps["app-a"] = [backup(repo, srcs["app-a"], "app-a", "COMPLETE" if i == 5 else "INCREMENTAL", days(i))
                      for i in (5, 4, 3, 2, 1)]
    # app-b: three healthy runs, then a run that failed before any snapshot -> red.
    snaps["app-b"] = [backup(repo, srcs["app-b"], "app-b", "INCREMENTAL", days(i)) for i in (4, 3, 2)]
    # app-c: five runs; the third newest was partial (exit 3) -> orange at window 5, green at window 2.
    snaps["app-c"] = [backup(repo, srcs["app-c"], "app-c", "INCREMENTAL", days(i)) for i in (5, 4, 3, 2, 1)]
    # app-d: one healthy run 30 days ago -> red (stale, staleDays 8).
    snaps["app-d"] = [backup(repo, srcs["app-d"], "app-d", "COMPLETE", days(30))]
    # nextcloud: healthy, newest run partial -> red.
    snaps["nextcloud"] = [backup(repo, srcs["nextcloud"], "nextcloud", "COMPLETE", days(i)) for i in (3, 1)]
    # A snapshot with only a type tag -> listed under "(untagged)".
    snaps["(untagged)"] = [backup(repo, srcs["untagged"], None, "COMPLETE", days(1))]

    def status(app, **rec):
        rec = {"app": app, "type": "INCREMENTAL", "exit": 0, "forget_exit": 0, "snapshot": None,
               "started": None, "finished": None, "host": "selftest", "message": "", **rec}
        with open(os.path.join(status_dir, f"{app}.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")

    status("app-a", snapshot=snaps["app-a"][-1][:8], finished=iso(days(1)), forget_exit=1)
    status("app-a", snapshot="deadbeef", exit=1, finished=iso(days(20)), message="forgotten run")
    status("app-b", exit=1, started=iso(days(1)), finished=iso(days(1) + timedelta(minutes=1)),
           message="repository unreachable")
    status("app-c", snapshot=snaps["app-c"][2], exit=3, finished=iso(days(3)), message="some files unreadable")
    status("nextcloud", snapshot=snaps["nextcloud"][-1][:8], exit=3, finished=iso(days(1)))
    status("app-e", exit=2, finished=iso(days(2)), message="never produced a snapshot")
    with open(os.path.join(status_dir, "app-e.jsonl"), "a") as f:
        f.write("not json\n")
    status("app-e", exit=1, message="no time, cannot be placed")

    # Read-only from here on: files 0444, directories 0555.
    for root in (repo, status_dir):
        for d, dirs, files in os.walk(root):
            for n in files:
                os.chmod(os.path.join(d, n), 0o444)
            os.chmod(d, 0o555)
    before = tree_state(repo)

    cache = os.path.join(tmp, "cache")
    os.makedirs(cache)
    os.chmod(cache, 0o777)
    config = os.path.join(tmp, "config.json")
    with open(config, "w") as f:
        json.dump({"window": 5, "staleDays": 8, "refreshSeconds": 3600, "repos": [
            {"id": "main", "name": "Main", "repository": repo, "passwordEnv": "SELFTEST_PASSWORD",
             "statusDir": status_dir},
            {"id": "broken", "repository": os.path.join(tmp, "missing"), "passwordEnv": "SELFTEST_PASSWORD"},
        ]}, f)
    os.chmod(config, 0o444)

    port = free_port()
    env = dict(os.environ, CONFIG=config, PORT=str(port), HOST="127.0.0.1",
               SELFTEST_PASSWORD=PASSWORD, RESTIC_CACHE_DIR=cache, HOME=tmp)
    kw = {"user": 65534, "group": 65534} if os.getuid() == 0 else {}
    print(f"server as uid {kw.get('user', os.getuid())} on port {port}", flush=True)
    server = subprocess.Popen([sys.executable, SERVER], env=env, **kw)
    try:
        run_checks(port, snaps)
    finally:
        server.terminate()
        server.wait(timeout=10)

    check(tree_state(repo) == before, "repository unchanged (no lock files, no writes)")
    for d, _, _ in os.walk(tmp):
        os.chmod(d, 0o755)
    shutil.rmtree(tmp)
    if FAILURES:
        sys.exit(f"{len(FAILURES)} check(s) failed")
    print("all checks passed")


def run_checks(port, snaps):
    deadline = time.time() + 60
    while True:
        try:
            code, ov = get_json(port, "/api/repos/main")
            code_b, ovb = get_json(port, "/api/repos/broken")
            if ov.get("refreshedAt") and ovb.get("refreshedAt"):
                break
        except (urllib.error.URLError, ConnectionError, ValueError):
            pass
        if time.time() > deadline:
            sys.exit("server did not come up")
        time.sleep(0.3)

    code, cfg = get_json(port, "/api/config")
    check(code == 200 and cfg["window"] == 5 and cfg["staleDays"] == 8, "/api/config window and staleDays")
    check([r["id"] for r in cfg["repos"]] == ["main", "broken"] and cfg["repos"][1]["name"] == "broken",
          "/api/config lists both repos, name defaults to id")
    code, _, body = get(port, "/")
    check(code == 200 and b"<html" in body, "/ serves index.html")
    check(get(port, "/healthz")[0] == 200, "/healthz")

    check(ovb["error"] and ovb["apps"] == [], "a broken repository reports its read error")
    check(ov["error"] is None and ov["snapshots"] == 17, "main repository read, 17 snapshots")
    apps = {a["app"]: a for a in ov["apps"]}
    expected = {"app-a": "green", "app-b": "red", "app-c": "orange", "app-d": "red",
                "app-e": "red", "nextcloud": "red", "(untagged)": "green"}
    for app, colour in expected.items():
        check(apps.get(app, {}).get("health") == colour, f"health {app} = {colour} (got {apps.get(app, {}).get('health')})")
    check(set(apps) == set(expected), "apps are the non-type tags plus (untagged) and status-only apps")
    check(apps["app-a"]["count"] == 5 and apps["app-a"]["complete"] == 1 and apps["app-a"]["incremental"] == 4,
          "app-a counts 1 complete + 4 incremental, forgotten status line dropped")
    check(apps["app-a"]["recent"] == ["ok"] * 5, "app-a recent statuses")
    check(apps["app-b"]["last"]["status"] == "failed" and apps["app-b"]["last"]["snapshot"] is None
          and apps["app-b"]["count"] == 3, "app-b newest run is a failed run without snapshot")
    check(apps["app-c"]["recent"] == ["ok", "ok", "partial", "ok", "ok"], "app-c partial run merged by full id")
    check(apps["nextcloud"]["last"]["status"] == "partial" and apps["nextcloud"]["last"]["exit"] == 3,
          "nextcloud partial run merged by short id")
    check(apps["app-e"]["count"] == 0 and apps["app-e"]["failures"] == 1, "app-e: one placeable failed run")

    code, ov2 = get_json(port, "/api/repos/main?window=2")
    check(code == 200 and {a["app"]: a["health"] for a in ov2["apps"]}["app-c"] == "green",
          "window=2 turns app-c green")
    hs = [a["health"] for a in ov2["apps"]]
    check(ov2.get("counts") == {h: hs.count(h) for h in ("green", "orange", "red", "unknown")},
          "counts match the apps' health")
    check(get(port, "/api/repos/main?window=abc")[0] == 400, "non-integer window -> 400")
    check(get_json(port, "/api/repos/main?window=1000")[1]["window"] == 100, "window clamped to 100")

    code, a = get_json(port, "/api/repos/main/apps/app-a")
    runs = a["runs"]
    check(code == 200 and len(runs) == 5, "app-a history has 5 runs")
    check([r["time"] for r in runs] == sorted((r["time"] for r in runs), reverse=True), "runs newest first")
    newest = runs[0]
    check(newest["snapshot"] == snaps["app-a"][-1] and newest["forgetExit"] == 1, "forget failure carried over")
    check(newest["type"] == "incremental" and runs[-1]["type"] == "complete", "run types from type tags")
    check(newest["filesTotal"] == 3 and newest["dataAdded"] is not None and newest["duration"] is not None,
          "summary fields present")
    code, b = get_json(port, "/api/repos/main/apps/app-b")
    check(b["runs"][0]["message"] == "repository unreachable" and b["runs"][0]["exit"] == 1, "failed run message and exit")
    check(get(port, "/api/repos/main/apps/%28untagged%29")[0] == 200, "(untagged) app reachable")
    check(get(port, "/api/repos/main/apps/nope")[0] == 404, "unknown app -> 404")
    check(get(port, "/api/repos/nope")[0] == 404, "unknown repo -> 404")

    sid = newest["snapshot"]
    root = newest["paths"][0]
    code, ls = get_json(port, f"/api/repos/main/snapshots/{sid[:8]}/ls?path={root}")
    names = [(e["name"], e["type"]) for e in ls.get("entries", [])]
    check(code == 200 and names == [("sub dir", "dir"), ("config.yaml", "file"), ("run.txt", "file")],
          f"ls one level, dirs first ({names})")
    code, ls_root = get_json(port, f"/api/repos/main/snapshots/{sid}/ls?path=/")
    check(code == 200 and len(ls_root["entries"]) == 1 and ls_root["entries"][0]["type"] == "dir", "ls of /")

    code, hdr, body = get(port, f"/api/repos/main/snapshots/{sid}/download?path={root}/config.yaml")
    check(code == 200 and body == b"name: app-a\n", "single file download bytes")
    check("filename*=UTF-8''config.yaml" in hdr.get("Content-Disposition", ""), "RFC 5987 filename")
    check(hdr.get("Transfer-Encoding") == "chunked", "download is chunked")
    code, hdr, body = get(port, f"/api/repos/main/snapshots/{sid}/download?path={root}/sub%20dir")
    check(code == 200 and "sub%20dir.zip" in hdr.get("Content-Disposition", ""), "directory download named .zip")
    try:
        z = zipfile.ZipFile(io.BytesIO(body))
        members = {n.rstrip("/").split("/")[-1]: n for n in z.namelist()}
        blob = z.read(members["blob.bin"])
        check(blob == hashlib.sha256(b"app-a").digest() * 512, "zip contains the file with its bytes")
    except (zipfile.BadZipFile, KeyError) as e:
        check(False, f"directory download is a valid zip ({e})")

    bad = [
        (f"/api/repos/main/snapshots/xyz!/ls?path=/", 400, "non-hex snapshot id"),
        (f"/api/repos/main/snapshots/abc/ls?path=/", 400, "too short snapshot id"),
        (f"/api/repos/main/snapshots/{sid}/ls?path=relative", 400, "relative path"),
        (f"/api/repos/main/snapshots/{sid}/ls?path=/a%00b", 400, "NUL in path"),
        (f"/api/repos/main/snapshots/0000000000/ls?path=/", 404, "unknown snapshot"),
        (f"/api/repos/main/snapshots/{sid}/ls?path={root}/nope", 404, "missing directory"),
        (f"/api/repos/main/snapshots/{sid}/ls?path={root}/config.yaml", 404, "ls of a file"),
        (f"/api/repos/main/snapshots/{sid}/download?path={root}/nope", 404, "missing download path"),
        (f"/api/repos/main/snapshots/{sid}/delete?path=/", 404, "unknown action"),
    ]
    for path, want, what in bad:
        got = get(port, path)[0]
        check(got == want, f"{what} -> {want} (got {got})")


if __name__ == "__main__":
    main()
