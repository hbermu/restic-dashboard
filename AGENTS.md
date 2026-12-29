# AGENTS.md

A read-only web dashboard over restic repositories: per-tag health, run history, a snapshot browser and downloads. `README.md` covers configuration and running; the behaviour contract is `.agent/features/` (start at `.agent/README.md`); this file holds the rules and the gotchas the code does not state. `CLAUDE.md` is a symlink to this file.

## Rules

- **Standard library only — no pip, no venv, no build step.** The server is `src/server.py`, the page is the single file `src/index.html` with inline CSS, JS and icons. restic is the only binary dependency and comes from the official image (`Dockerfile`).
- **Read-only, always.** Every restic call goes through `restic_cmd`, which adds `--no-lock`; arguments are a list and never pass through a shell. No route may write, delete, restore, unlock or trigger anything; the only action besides viewing is a download.
- **Validate before restic sees it.** Snapshot ids must match `HEX` and resolve against the cached list (`find_snapshot`); paths go through `clean_path`. A new route that takes user input gets the same treatment and a 400/404 check in `selftest.py`.
- **Self-contained and anonymous.** This repository is public: no operator hostnames, IP addresses, internal domains, account names, emails, tokens, or anything about where or how it is deployed. Examples use `example.com`, `/srv/restic`, `app-a`, `nextcloud`. `scripts/check-anon.sh` enforces it in the hook and in CI; put your own hostnames in the untracked `.anon-patterns.local` (one extended regex per line) so they are blocked without being published.
- **Spec drift is a bug.** A change under `src/` updates the matching `.agent/features/**` spec in the same commit (`.agent/conventions.md`). The hook blocks a commit that stages `src/` with no spec change; prefix the commit command with `SPEC_NOT_NEEDED=1` only when the change has no observable effect.
- **The status-line format is a public contract** (`.agent/features/status-lines/overview.md`): other people's backup scripts write it. Only add optional fields; never rename, drop or reinterpret one.
- **Pushing to `main` publishes an image** to `ghcr.io/<owner>/restic-dashboard`, tagged with the 7-character commit SHA, `main`, and the version on a `v*` tag. Never force-push and never move a tag.
- English for code, comments, UI text and commit messages; conventional commit messages.

## Commands

```sh
docker build -t restic-dashboard .
docker run --rm restic-dashboard python /app/selftest.py   # the whole test suite
sh scripts/check-anon.sh                                     # anonymity scan of the git index
```

There is no restic on a typical host, so the self-test runs in the image. It builds a throwaway repository, makes it read-only, runs the server as `nobody` and checks the API end to end; every requirement's test is listed in its spec by the label the self-test prints.

To look at the page, run the image against any repository (README → Quick start) and open it in a browser; the UI has no automated test.

## Hooks

`.claude/settings.json` wires `.claude/hooks/precommit.sh` before every Bash command. On `git commit` it runs `scripts/check-anon.sh` and the spec rule above and exits 2 to block. It sees the index *before* the command runs, so stage in one command and commit in the next; a `git add … && git commit` is checked against the old index.

## Gotchas

- **restic records nothing about a failed backup.** A run with no snapshot exists only as a status line; without `statusDir` a failing app looks merely stale, which is what the `staleDays` rule is for.
- **`restic ls <id> <dir>` prints `<dir>` itself and its direct children** (plus the snapshot as the first line). `Handler.ls` drops the directory's own node and uses it to tell a missing path or a file from an empty directory.
- **Snapshot lists are cached** for `refreshSeconds`; status lines are re-read on every request. A snapshot newer than the last read is unknown to `find_snapshot` (404) and its status line is dropped as "forgotten" until the next refresh.
- **Partial is exit 3.** restic exits 3 when it wrote a snapshot but could not read some files; that run has a snapshot and is still not ok.
- **`summary` exists only in snapshots written by restic 0.17 or later**; older snapshots show no sizes, counts or duration, which is expected.
- **A download cannot report a late error by status code**: headers are already sent. `Handler.download` omits the terminating chunk instead, so the client sees a truncated transfer rather than a silently short file. Keep it that way.
- **Repository files are 0600, owned by whoever wrote them.** The image runs as root by default; running it as the repository owner's uid (`--user`) works because `/cache` is world-writable. The self-test chmods its repository to 0444/0555 and runs the server as `nobody`, because root ignores file modes.
- **`restic --no-lock` still writes to the cache directory** (`RESTIC_CACHE_DIR`, `/cache` in the image); only the repository stays untouched.
