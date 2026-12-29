# `.agent/`

This directory is the contract between AI agents and the code. Everything in it is canonical: when the code and a spec disagree, the spec stands until the disagreement is resolved, by fixing the code or by updating the spec in the same commit.

## What is here

- `conventions.md` — how specs are written: EARS notation, the spec format, naming, the update and deletion rules, the audit protocol.
- `features/` — one directory per feature, each with an `overview.md` and optional sub-spec files for a finer piece (for example `snapshot-browser/downloads.md`). `features/README.md` is the index.

## Priority

1. `.agent/features/**` — the observable behaviour.
2. `AGENTS.md` — repository rules, commands and gotchas (`CLAUDE.md` is a symlink to it).
3. `README.md` — the human-facing description; it must never contradict the specs.

## What is not here

- Design rationale, history or diagrams: the code is the architecture, a spec is the observable contract.
- Tasks, TODOs, plans or change logs: those belong to a session, not to the repository.
- Tombstones for removed features: a removed feature's directory is deleted.
- External links: no URLs in any file under `.agent/`; `README.md` is the only place for them.

## How to use it

1. Before changing code, read the `overview.md` of every feature the change touches and the sub-specs it names.
2. Change the code.
3. Update every affected spec in the same commit, starting from `features/_template.md` for a new one.
4. When a feature is removed, delete its directory in the same commit.
5. Run the self-test (`AGENTS.md` → Commands) before committing.
