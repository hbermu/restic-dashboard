# Conventions for `.agent/` specs

## EARS notation

Every requirement is one sentence in EARS (Easy Approach to Requirements Syntax), using one of four patterns. Use `shall` in every requirement; `should`, `may` and `will` state nothing.

1. **Ubiquitous** — always active: `The <subsystem> shall <response>.`
   - `The server shall run every restic command with --no-lock.`
2. **Event-driven** — triggered by an event: `When <trigger>, the <subsystem> shall <response>.`
   - `When the viewer clicks an app, the dashboard shall open its run history.`
3. **State-driven** — active while a condition holds: `While <state>, the <subsystem> shall <response>.`
   - `While a dialog is open, the address bar shall carry the deep link of its app.`
4. **Conditional** — active when a condition is true: `If <condition>, then the <subsystem> shall <response>.`
   - `If the snapshot id is not hexadecimal, then the server shall answer 400.`

Patterns may be combined when that reads more clearly (`While …, when …, the … shall …`). Requirements are numbered within their file; when inserting one, renumber the rest.

## Spec format

Every spec follows `features/_template.md`. Sections, in order:

1. **Title** — `# <Feature name>`.
2. **Purpose** — one paragraph, as a block quote.
3. **Source files** — repository paths and what each contributes.
4. **Configuration used** — keys of the JSON config file, environment variables and query parameters the feature reads; `none` if it reads none.
5. **Requirements** — the numbered EARS list. This is the contract; the prose around it is not.
6. **HTTP API** — only when the feature serves endpoints: method, path, answer.
7. **Tests covering this** — the `selftest.py` checks that exercise the requirements, by their printed label, or `none` with the reason.
8. **Non-goals** — what the feature deliberately does not do, one per bullet.

## Naming

- Feature directories and spec files are `kebab-case`; collections are plural (`status-lines`, not `status-line`).
- Every feature directory has an `overview.md`; a sub-spec is named after the piece it covers (`downloads.md`).

## Update rule

Behaviour change → spec change, in the same commit. Spec drift is a bug. A refactor with no observable effect needs no spec change, but a renamed or split source file is updated in the `Source files` list.

The pre-commit hook (`.claude/hooks/precommit.sh`) blocks a commit that stages `src/` without staging anything under `.agent/features/`. The escape is `SPEC_NOT_NEEDED=1` on the commit command, and only for a change with no observable effect (a comment, a rename).

## Deletion rule

When a feature is removed, delete its directory and its row in `features/README.md` in the same commit, along with code and tests that served only it. No tombstones, no `(removed)` markers.

## Audit protocol

The hook catches a missing spec change, not a spec sentence that quietly stopped being true. When changing code:

1. **Before** — grep `.agent/features/` for the file, the function names and the user-visible behaviour you are about to touch, and read every matching spec's requirement list.
2. **During** — rewrite each requirement your change makes false, add one per new behaviour, delete the ones whose behaviour is gone.
3. **After** — reread every modified spec against the diff; check that every identifier a spec names (function, field, CSS class, storage key, status code) still exists with that exact spelling.
4. **Unrelated drift** you notice is fixed in the same commit, not carried forward.

To audit a feature, walk every numbered requirement and record met / not met with `file:line` evidence.

## No external references

Specs reference only files and identifiers in this repository and other specs under `.agent/features/`. Tools and formats (restic, EARS, zip, RFC 5987) may be named, never linked.
