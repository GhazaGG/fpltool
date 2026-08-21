# FBref 403 Unblock — Pending Task Note

## Task summary

Placeholder/notes for the next work session: resolve FBref's HTTP 403 so the scraper can
ingest advanced per-90 stats. **Not attempted yet** — recorded so tomorrow's session starts
with context.

## Relevant previous context

- `scraper/fbref.py` already handles failure gracefully (`fetch_table` → `None`,
  `run.py` logs `fbref_*: failed`, never crashes). The code path is correct; only access is blocked.
- Follow-up #2 (FBref↔FPL ID mapping) and the position-mirror filter are both **gated** on
  this: they need FBref player IDs and `detailed_position` that only a working FBref scrape provides.

## What's known so far (investigation done today)

- Bare `requests` → 403, both with `Mozilla/5.0` and a full Chrome header set.
- `cloudscraper` → still 403.
- Conclusion: not a header/UA issue — a hard Cloudflare JS-challenge block on FBref.

## Options (from analysis, no decision made)

- **A. Headless browser** (Playwright/Selenium driving real Chrome) — recommended; standard
  reliable fix for Cloudflare, keeps FBref as spec'd. Cost: heavy dep (~browser download).
- **B. Different source** — Understat (xG/xA only) or StatsBomb (free, data-repo setup).
  Loses key passes/progressive carries/tackles that only FBref has cleanly.
- **C. Ship FPL-only** — leave FBref blocked; tool loses its advanced-stats reason to exist.

## Files affected

- None yet (no code changed).

## Technical decisions

- None made. Recommendation on record: Option A.

## Verification performed

- 403 confirmed across `requests` (two header sets) and `cloudscraper`.

## Final result

Blocked; parked for next session.

## Unresolved issues or follow-up work

1. Decide A/B/C and implement. If A: add headless-browser fetch to `scraper/fbref.py`,
   keeping the existing `fetch_table`/`parse_*` interface so parsing logic is untouched.
2. After unblock: verify `STAT_PAGES`/`*_COLUMNS` constants against the live FBref page
   (they were written from assumption, never confirmed).
3. Then do #2 (FBref↔FPL ID mapping) so stats actually attach and the position-mirror filter engages.
