---
name: update-venue-facts
description: Re-check, correct, upgrade or downgrade sensory facts and quiet spots for an existing CalmOut venue (data/venues.json), e.g. after a site visit, a new official source, a caregiver report, or an audit of stale or unproven data. Use when the user asks to verify, audit, refresh or fix venue information.
---

# Update or audit venue facts

## Golden rules
- A fact moves **up** a tier only with new evidence:
  - `unknown` → `ai_estimate`: only for ambient senses, and needs a `reason`
  - → `reported`: needs a real report source
  - → `verified`: needs an official URL
- A fact moves **down** as soon as its evidence is gone or doubtful: a dead link, a page that no
  longer says it, or an unconfirmed count. When in doubt, go down.
- Never delete an `unknown` just because it looks bad in the UI. Honest gaps are a feature.
- Keep `fact_id`s stable. Tests, saved community reports in users' browsers, and AI citations
  reference them. Change details, not IDs. If an ID must change, search the repo for it first.

## Audit routine
1. For each `verified` fact and quiet spot, fetch its `source_url` and confirm the page still supports
   `detail` and `hours`. Note the result.
2. For each `reported` item, ask the user where the report came from. If it was demo text, downgrade it.
3. For each `ai_estimate`, check the `reason` is a general ambient pattern, not a specific claim.
4. Update `verified_date` (today) only on items you actually re-checked.
5. Run:
   ```bash
   python3 .claude/hooks/check_venues.py
   cd calmout-deploy && python -m unittest discover -s tests -v
   ```
   Some tests pin specific facts (for example the Gardens by the Bay morning-to-evening flip and
   the Northpoint City library). If a real-world change breaks one, tell the user before editing
   the test.
6. Summarise for the user in a table: fact | old tier → new tier | evidence | action needed.
