---
name: add-venue
description: Add a new Singapore venue to CalmOut (data/venues.json) with zones, quiet spots and sensory facts that follow the verified / reported / AI-estimate / not-confirmed tier rules. Use when the user asks to add a location, place, mall, attraction or venue.
---

# Add a venue to CalmOut

People will rely on this data in real life. Do not guess. Leaving a fact `unknown` is always
better than inventing one.

## 1. Confirm scope with the user
- Venue name and area in Singapore.
- The demo is deliberately limited to 2 venues, and
  `test_demo_contains_only_gbtb_and_one_mall` in `calmout-deploy/tests/test_grounding.py` asserts
  it. Tell the user this test must be updated and confirm they want to expand scope.

## 2. Research (sources first)
- Search the web for the official venue site, `.gov.sg` pages (NLB, NParks, NHB…) and recognised
  autism / accessibility orgs (Autism Resource Centre, SG Enable, Rainbow Centre, SAA).
- For each source record: the exact URL, page title, and what it actually says.
- Only these make a fact `verified`. If the official domain is not in `TRUSTED_OFFICIAL_DOMAINS` in
  `src/verification.py`, ask the user before adding it.
- Blogs, reviews and parent forums can support `reported`. Say plainly in `reported_summary` where it came from.
  Never invent counts like "reported by 6 families".

## 3. Build the entry
Copy the shape of an existing venue in `data/venues.json` exactly:
- `id` (snake_case), `name`, `category`, `area`, `address`, `hours`, `tagline`, `featured_story`
- `zones[]`: `id` (prefix with a short venue code, e.g. `nex_`), `name`, `description`, `tags`,
  `nearest_quiet_zone_id` (must be a quiet_spots id, or null), `recommended_time`
- `quiet_spots[]`: only `verified` (with source) or `reported`. If none is known, use an empty
  list. The "Too much" button then honestly says none is confirmed.
- `facts[]`: aim to cover all 12 senses for each relevant zone and time window. For each fact:
  `fact_id`, `zone_id`, `sense_id`, `time_windows`, `present`, `location_intensity`,
  `short_label` (≤ 8 words), `detail` (1–2 literal sentences), `tier` plus that tier's required fields
  (see CLAUDE.md table). Set `verified_date` to today's date.
- `ai_estimate` is allowed **only** for ambient senses (crowds, aircon, heat/humidity, background
  noise, smells). Everything else without a source is `unknown` with a practical `next_step`.

## 4. Check
```bash
python3 .claude/hooks/check_venues.py
cd calmout-deploy && python -m unittest discover -s tests -v
```
- Update the venue-count test and README "Key Features" if scope changed.
- Run the app and look at the venue on the map (it may need map coordinates in `src/static/app.js`;
  search for an existing venue id there).

## 5. Report back
List each fact grouped by tier with its source, and list every `unknown` so the user can verify
them in person.
