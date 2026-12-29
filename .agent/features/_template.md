# <Feature name>

> One paragraph: what this feature gives the person looking at the dashboard.

## Source files

- `src/<file>` — what it contributes to this feature

## Configuration used

- `<configKey>` / `ENV_VAR` / `?param=` — what it changes (or `none`)

## Requirements

EARS patterns:
- Ubiquitous: `The <subsystem> shall <response>.`
- Event-driven: `When <trigger>, the <subsystem> shall <response>.`
- State-driven: `While <state>, the <subsystem> shall <response>.`
- Conditional: `If <condition>, then the <subsystem> shall <response>.`

1. The <subsystem> shall <response>.
2. When <trigger>, the <subsystem> shall <response>.

## HTTP API

(Only when the feature serves endpoints; otherwise delete this section.)

| Method | Path | Answer |
|--------|------|--------|
| GET | `/api/...` | `{ field: type }` |

## Tests covering this

- `selftest.py` — "<printed check label>": what it asserts

## Non-goals

- <One thing this feature does not do per bullet>
