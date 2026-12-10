# CalmOut: project instructions for Claude

CalmOut helps autistic people in Singapore, and their parents/guardians, decide whether a place will
feel comfortable **for them specifically** before they go, then plan a calm visit. It began as a
skeleton demo for the JustBuildLah Google prompt-building competition. It is a **planning aid, not
medical advice**.

People act on this app's information about real places, so **accuracy matters more than
features.** When unsure whether something is true, mark it as not confirmed. Never guess.

## Repo layout

The app lives in `calmout-deploy/`. Run commands from there.

| Path | What it is |
|---|---|
| `data/venues.json` | Single source of truth: senses, support levels, venues, zones, quiet spots, facts |
| `src/scoring.py` | Colour grid (1–5 × 0–3), 1–5 scale + old-profile conversion, condition presets, community-report merge, "Too much" quiet-spot lookup |
| `src/planning.py` | Support level shapes the Visit guide (runs after the Verification Gate) |
| `src/verification.py` | Verification Gate: strips invented IDs/quiet rooms from AI output; scout tier classifier |
| `src/gemini_service.py` | All AI calls (Gemini), plus offline fallbacks when no API key is set |
| `src/app.py` | FastAPI routes; serves the frontend; demo-guard middleware |
| `src/guards.py` | Access code, per-person AI rate limit, daily AI cap, photo limits |
| `src/static/` | Frontend: plain `index.html` + `app.js` + `styles.css`, no build step, `localStorage` for profile/memory/display theme/last guide |
| `src/static/sw.js`, `manifest.webmanifest`, `icons/` | Add to Home Screen and offline start (`/sw.js` is served from the root by `app.py`) |
| `tests/test_design_tokens.py` | Contrast ≥4.5:1 in every display theme; status colours only on statuses |
| `tests/test_demo_guards.py` | Access code, rate limit, daily cap, photo limits, events; AI never gets name or diagnosis |
| `DATA_REVIEW.md` / `DEMAND_TESTING.md` | Human checklist for the data; kit for tester and NGO rounds |
| `prompts/*.md` | System prompts for the 4 AI jobs (route plan, review summary, onboarding, scout) |
| `tests/test_grounding.py` | 12 unittest tests for determinism and anti-hallucination |

## Commands

```bash
cd calmout-deploy
pip install -r requirements.txt
python -m unittest discover -s tests -v        # must pass before any commit
uvicorn src.app:app --reload --port 8080        # http://localhost:8080
python3 ../.claude/hooks/check_venues.py        # data tier-rule check (also runs automatically)
```

The app runs fully **without** `GEMINI_API_KEY`: every AI feature has a local fallback, labelled
"local preview". Put the key in `calmout-deploy/.env` (copy `.env.example`). Never commit `.env`.

## The 3 information tiers (core rule: "no source, no claim")

Every fact and quiet spot carries a `tier`. The UI shows it, so it must be honest.

| Tier | UI label | Requires |
|---|---|---|
| `verified` | ✓ Verified | `source_url` (official venue / `.gov.sg` / recognised accessibility org), `source_title`, `verified_date` |
| `reported` | 👥 Caregiver report | `reported_summary` from real visitor/caregiver reports |
| `ai_estimate` | ✨ AI estimate | One-line `reason`; **only** ambient senses: `crowds`, `cold_aircon`, `heat_humidity_mist`, `background_noise`, `strong_smells` |
| `unknown` | ⚪ Not confirmed | `present: "unknown"`, `location_intensity: null`, a practical `next_step` |

Hard rules, enforced in code. Keep them that way:
- **Never invent facilities.** No quiet room, sensory room, lift, ear-defender loan or show time
  without a source. Quiet spots are only `verified` or `reported`.
- **Community reports may upgrade `unknown` → `reported` only.** They attach as a note to
  anything else and **never overwrite `verified`** (`score_venue` in `src/scoring.py`).
- **Colours come from one lookup grid in code, never from AI.** `COLOUR_GRID` in `src/scoring.py`
  maps sensitivity (1–5) × location intensity (0–3) to green / amber / red. Unknown is always grey.
  Support level never changes colours. `tests/test_colour_grid.py` pins every cell, and the README
  section "How CalmOut decides colours" must match. Change all three together, and only when asked.
- **AI output must cite real IDs.** Route plans cite `fact_id`s and `escape_quiet_spot_id`s from
  `venues.json`. `verify_roadmap` strips anything else. Don't weaken the Verification Gate to make AI
  output pass. Fix the prompt instead.
- `present`/`location_intensity` must agree: `no` → 0, `yes` → 1–3, `unknown` → null.
- If you change the ambient-senses list, update both `src/verification.py`
  (`AMBIENT_ESTIMABLE_SENSES`) and `.claude/hooks/check_venues.py`.

## Product rules

- **Scope for now:** conditions `autism` and `adhd`, one or more per person (`conditions` list;
  Sensory Processing is "coming soon"). Condition presets are a draft (values 2–4, highest per
  sense) the user confirms. Only the user can set 5, and their own choices (`user_overrides`)
  always win. Sensitivity is 1–5. Profiles without `scale_version: 2` are old 1–3 profiles and
  are converted once (1→1, 2→3, 3→5).
  Two venues: `gardens_by_the_bay` and `northpoint_city`. A test asserts the two-venue scope, so
  adding a venue means updating that test deliberately (use the `add-venue` skill).
- **Two roles at login:** `caregiver` ("I'm the parent/guardian") and `self` ("I'm the user").
  Caregiver copy uses the person's name and gentle scripts to say aloud. Self copy uses "you" and
  calm self-cues.
- **12 sense IDs:** `sudden_noise`, `background_noise`, `loud_music`, `crowds`,
  `bright_flashing_lights`, `dim_dark_spaces`, `cold_aircon`, `heat_humidity_mist`,
  `strong_smells`, `touch_contact`, `animals_closeup`, `transitions`.
- **Support levels:** `mild` = Gentle support, `moderate` = Steady support, `high` = High sensory
  support. They shape the plan, not colours: Gentle keeps amber areas with a tip; Steady makes them
  optional with a break after; High leaves amber and red areas out where possible and shows the
  quiet spot on every step. Red areas are always optional.
- **Visit guide** (formerly "Free & Easy") is one page with jump-to sections: Before you go ·
  Key moments · Places · Break spots. It runs closed-world, with **search OFF** and only
  `venues.json` data.
- **"Too much" button:** zero questions, instant, pure code. It shows the nearest recorded quiet
  spot. If none exists, it says so honestly.
- **Privacy:** never store raw photos. Photo summaries describe only the sensory environment, never
  people or faces. Profile data stays in the browser (`localStorage`). Photos are shrunk and
  re-saved on the phone (drops GPS data). **Never send the person's name or diagnosis to the AI:**
  the name goes as `[NAME]` and `_restore_name` puts it back; the code adds conditions itself.
- **Demo guards** (`src/guards.py`, all env vars, all optional): `CALMOUT_ACCESS_CODE`,
  `CALMOUT_FEEDBACK_URL`, `CALMOUT_AI_PER_MINUTE` (6), `CALMOUT_DAILY_AI_LIMIT` (300, then offline
  preview). Usage events are a fixed list of names with no identifiers (`EVENT_NAMES` in `app.py`);
  extra fields only from fixed lists (venue ID, time of day, yes/maybe/no). Never free text.
- **This test round runs with no AI key.** Don't show AI-only features (e.g. photo upload) or
  say AI is doing something when `gemini_configured` is false (the "AI estimate" data tier is fine).
- **Clear my data** (Profile) removes profile, trips, reports and the saved guide. Any new
  personal `localStorage` key must be added to `clearPersonalData()` in `app.js`.
- **Navigation:** `setView` adds a history step so the phone's Back button works; one `h1` per
  screen, focus moves to it on screen change. Keep heading levels in order (axe checks this).

## Design rules (src/static/styles.css)

- **Every colour and size is a design token** (CSS variable). Display themes (Postcard default,
  Dusk, Big & simple) only override token values. Never hard-code a colour in a component
  (the small scene illustrations in `app.js` are the one exception).
- **Colours are reserved for meaning.** Green = All good, amber = Easy with support, red = Plan
  ahead, grey = Still checking, purple = Optional. Use them only via `.status--*` pills and the
  group stripes (`tests/test_design_tokens.py` enforces this). Quiet spots and breaks use the
  solid green-border `.quiet-card`. Everything else is teal, sand or ink.
- **A status is always icon + word** (`statusPill()` in `app.js`), never colour alone.
- **One card style per meaning:** `.card` information, `.venue-hero` the place, `.quiet-card`
  quiet spot/break, `.notice` something to act on in the app.
- **Accessibility:** text in rem tokens (≥1rem body, follows the phone's text size), contrast
  ≥4.5:1, tap targets ≥44px (`--tap`), no motion under `prefers-reduced-motion`.

## Writing style for anything users see

Users may have short attention spans or be overwhelmed. Write warm, literal, calm and
non-medical. Use very few words. Avoid alarming words, exclamation marks and sarcasm. Follow the
word limits in `prompts/route_guide.md` and `prompts/review_summary.md`. Use British/Singapore
spelling (personalisation, colour). See the `write-calm-copy` skill.

## Working agreements

- Run the tests and the data check before committing. Add a test when adding a rule.
- Keep business logic deterministic and in Python. Use AI only for wording, summarising and
  research, and always behind the Verification Gate.
- Don't commit secrets, `.env`, `__pycache__/` or user photos.
- Small, focused commits with plain-English messages.

## Known gaps (from the competition build)

- Default model `gemini-4-hydrogen`, fallbacks `gemini-4-neon`, `gemini-3.5-flash-lite`. Check
  they still work, or set `GEMINI_MODEL`.
- Every `verified_date` is `2026-12-05` and the `reported` items cite counts like "Reported by 6
  parent visits". Confirm these are real before any public launch (`DATA_REVIEW.md`). If not,
  downgrade them to `ai_estimate`/`unknown` or re-verify. Don't change them without the owner's OK.
- Community reports and trip memory live only in the browser. There is no backend storage or real
  login yet.
- The open-world scout (`/api/scout`) depends on Gemini's Google Search grounding format.
