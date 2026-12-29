# Feature specs

One row per feature directory. Start with `overview.md`; read a sub-spec when the change touches that piece.

| Feature | Purpose | Sub-specs | Status |
|---------|---------|-----------|--------|
| [`repositories/`](repositories/overview.md) | The config file, reading snapshot lists in the background, the read-only guarantee, repository errors | — | implemented |
| [`status-lines/`](status-lines/overview.md) | The public contract for the JSON Lines a backup script writes, and how lines merge with snapshots | — | implemented |
| [`run-history/`](run-history/overview.md) | Apps derived from tags, and every run of an app newest first | — | implemented |
| [`app-health/`](app-health/overview.md) | The green / orange / red / unknown colour of an app over its newest runs | — | implemented |
| [`snapshot-browser/`](snapshot-browser/overview.md) | Browsing a snapshot one directory at a time | `downloads.md` | implemented |
| [`dashboard-ui/`](dashboard-ui/overview.md) | The single page: grid and list views, search, filters, window control, deep links, theming | — | implemented |

## Adding a feature

1. Copy `_template.md` to `<feature>/overview.md`.
2. Fill in every section (`../conventions.md`).
3. Add a row to this table.
4. Name the new feature in the `Non-goals` of any feature it borders.
