# Dashboard UI

> One self-contained page (`src/index.html`, no external assets) that shows every app of a repository as a card or a row, lets the viewer narrow and re-weigh them, and opens the run history and snapshot browser in a dialog.

## Source files

- `src/index.html` — markup, styles and script of the whole page: `store`, `init`, `renderRepos`, `renderFilters`, `setView`, `load`, `render`, `parseHash`, `openApp`
- `src/server.py` — serves `index.html` at `/` and `/index.html`

## Configuration used

- `GET /api/config` — `window` (initial window control value) and `repos`
- `localStorage` keys `rd.view`, `rd.window`, `rd.repo` — per-viewer preferences

## Requirements

1. The page shall be in English and format dates, relative times and numbers with the browser's locale.
2. The page shall load no resource from outside the server: styles, script, icons and favicon are inline.
3. The page shall follow `prefers-color-scheme` with a light and a dark palette.
4. The page shall draw its header, cards, list, summary tiles and dialog as rounded translucent surfaces with a backdrop blur (`.glass`).
5. The page shall show every app of the selected repository as a card (grid view) or a row (list view), and remember the choice in `localStorage` under `rd.view`.
6. A card shall show the health dot, the app name, the relative age of the newest run, its type badge, a status badge when it is not ok, one bar per run of the window (newest on the right, empty slots padded on the left, partial and failed in red), the snapshot count and the complete/incremental counts.
7. A row shall show the health dot, the app name, the newest run's date and type badge, the relative age of the newest ok run, the window bars and the snapshot count.
8. When the viewer types in the search box, the page shall show only apps whose name contains the text, case-insensitively.
9. When the viewer picks a filter chip (All, green, orange, red), the page shall show only apps of that health.
10. The page shall show the number of green, orange and red apps, the number of apps and snapshots, how long ago the repository was read, and the repository's read error when there is one.
11. If more than one repository is configured, then the page shall show one chip per repository and remember the selected one under `rd.repo`; with one repository it shall hide the chips.
12. When the viewer changes the window control, the page shall clamp it to 1–100, remember it under `rd.window`, and send it as `?window=` on every overview and run-history request.
13. If no valid window is stored, then the window control shall start at the configured `window`; a stored value is clamped to 1–100.
14. The page shall re-request the overview every 60 seconds.
15. When the viewer clicks an app, the page shall open a modal dialog with its run history and set the address to `#<repo>/<app>`, each part URI-encoded.
16. When the page loads or the address changes to `#<repo>/<app>`, the page shall select that repository if it is configured and open that app's dialog.
17. When the dialog closes (close button, Escape or a click on the backdrop), the page shall remove the hash from the address.
18. If no app matches the search and filter, then the page shall show "No app matches."
19. If an overview request fails before any overview has loaded, then the page shall show its error instead of the content; a failed run-history or listing request shows its error inside the dialog.
20. Every `localStorage` access shall be wrapped so that a browser without storage still renders the page with defaults.
21. The page shall escape every value that comes from a repository or a status line before inserting it into HTML.
22. While the viewport is at most 720 px wide, the dialog shall fill the whole screen, keep its header (title, back and close buttons) clear of the device's safe-area insets, place each run's Browse button below its details instead of beside them, and hide the file browser's modification-date column.

## Tests covering this

- `selftest.py` — "/ serves index.html": requirement 2's delivery; the rest of the page is checked by hand in a browser (README → Development).

## Non-goals

- Login, user accounts or per-user permissions.
- Any action besides viewing and downloading (no delete, no restore, no "run backup now").
- Languages other than English.
- A build step or framework: the page stays one hand-written file.
