# CalmOut

**CalmOut** helps autistic individuals and their parents/guardians know whether a place will feel comfortable or too much **for them specifically**, before they go—and builds a calm **Visit guide** grounded strictly in verified sources.

> *Planning aid, not medical advice.*

---

## Key Features & User Journey

1. **Role Selection (`Parent / Guardian` or `For me`):** Adapts tone, cues, and emergency support for caregivers vs. independent autistic users.
2. **Profile & Preferences (`Autism` and/or `ADHD` + Support Level + `1–5` Scale):**
   - Choose **one or more conditions** (Autism, ADHD; Sensory Processing coming soon). Each condition's preset fills in a **draft** the user checks and confirms.
   - 3 nicely phrased support levels: **Gentle support** *(Mild)*, **Steady support** *(Moderate)*, **High sensory support** *(Intensive)*. They shape the Visit guide, not the colours.
   - 12 sensory variables grouped into **4 expandable categories** (*Sound*, *Lights & Crowds*, *Comfort & Smells*, *Touch & Change*) rated on a `1–5` scale, persisted in `localStorage`. What someone loves or seeks is a separate question.
3. **Interactive Singapore Map (`Gardens by the Bay` & `Northpoint City`):**
   - **Gardens by the Bay:** Watch **Morning 🟢** flip to **Evening 🔴** in `0ms` pure deterministic code (a fixed colour grid, see [How CalmOut decides colours](#how-calmout-decides-colours)). Tap any item to view pinpointed live official sources (`✓ Verified`), caregiver notes (`👥 Caregiver report`), or succinct `✨ AI estimate` reasons.
   - **Northpoint City:** Demonstrates honest gap handling (**⚪ Not confirmed**, never guessed) paired with a verified quiet spot (**Yishun Public Library, Level 4 North Wing**).
4. **Multimodal Community Reviews on `⚪ Not confirmed` Items (Gemini vision + text):**
   - Tap any unconfirmed item to share a quick note and optional **photo**.
   - **Gemini** condenses long notes into 2–3 short bullet points and describes **only the sensory environment** in the photo (never faces; raw photos are never saved). The phone shrinks each photo to 1280px and re-saves it before sending, which also removes hidden details such as its GPS location.
   - Upgrades the item live to `👥 Caregiver report`—while backend code guarantees community reports can **never** overwrite `✓ Verified` official facts.
5. **Closed-World Visit guide (Gemini, Google Search OFF; formerly "Free & Easy"):**
   - One page with a sticky jump bar: **Before you go** (what to bring, what's left out, what's still being checked) · **Key moments** (each change in order, with what to say and have ready) · **Places** (status, time, what it's like, nearest quiet spot, sources) · **Break spots** (quiet places and planned breaks).
   - Cites exact `fact_id`s and quiet spots from `data/venues.json`, checked by our **Verification Gate**.
6. **Zero-Question Emergency `"Too much"` Button:**
   - Reads the active live zone immediately (zero extra questions), shows the nearest verified quiet spot in `0ms`, and **auto-opens a warm, large-print Quiet Card**.
7. **After-Visit Check-in & Visible Continuity:**
   - Survey saves mood, optional sensory score adjustments, and *"Remember for next time"* tags (`localStorage`), adapting the **Home** summary and the next **Visit guide**.
8. **Privacy by design:** profiles, trips and reports stay on the phone (`localStorage`). The AI never sees the person's name (it gets a placeholder that the server swaps back) or their diagnosis; it only sees the 1–5 sensitivities, helpers and the venue data.
9. **Ready for demand testing:** a demo notice on the welcome screen and footer, an optional access code, AI rate limits and a daily cap, a "Give feedback" link, a one-tap "Would you use CalmOut again?" after check-in, and anonymous usage counts (with place and time of day). **Clear my data** on the Profile screen resets a shared phone between testers. See [DEMAND_TESTING.md](DEMAND_TESTING.md) and [DATA_REVIEW.md](DATA_REVIEW.md).
10. **Works like an app:** add it to the Home Screen; the phone's Back button moves between screens; with no signal the app still opens and the last Visit guide is shown.
11. **Display settings (Aa button, every screen):** **Postcard** (default), **Dusk** (dark, dim) and **Big & simple** (larger text, fewer pictures). Text follows the phone's text-size setting, tap targets are at least 44px, and animation stops when the phone asks for reduced motion. Every screen passes an automated axe accessibility scan in all three themes.

---

## Architecture & Prompt Showcase

```text
calmout/
├── Dockerfile                 # Single-container Google Cloud Run deploy
├── LICENSE                    # MIT License
├── .env.example               # Placeholder only (GEMINI_API_KEY never committed)
├── data/venues.json           # Single source of truth (zones, fact_id, nearest_quiet_zone_id)
├── prompts/
│   ├── route_guide.md         # Closed-world Visit guide planner (Search OFF)
│   ├── review_summary.md      # Multimodal photo + text sensory summarizer
│   ├── onboarding.md          # Plain-English 1-5 preference draft helper (drafts capped at 4)
│   └── scout.md               # Open-world Search-Grounded scout
├── src/
│   ├── scoring.py             # Colour grid, 1-5 scale, condition presets, quiet-spot lookup
│   ├── planning.py            # Support level shapes the Visit guide
│   ├── verification.py        # Verification Gate + Facility Firewall
│   ├── gemini_service.py      # Gemini integration (default gemini-4-hydrogen)
│   ├── app.py                 # FastAPI backend + static mobile-first UI
│   └── static/                # Warm, mobile-app-style frontend
└── tests/test_grounding.py    # 12 automated determinism & anti-hallucination tests
```

---

## How We Checked It

```bash
python -m unittest discover -s tests -v
```

**80 automated tests** verify:
- 2-venue demo scope (`gardens_by_the_bay` and `northpoint_city`) and that only enabled conditions (`autism`, `adhd`) are accepted.
- Every one of the 20 colour-grid cells, unknown always grey, and support level never changing colours.
- The 1–5 scale labels, old-profile conversion, and the preset rules (cap at 4, highest per sense, user choice wins).
- Support level shaping the Visit guide (tips, optional areas, breaks, left-out areas).
- Design tokens: text contrast of at least 4.5:1 in all three display themes, status colours used only for statuses, rem-based text and reduced-motion support.
- Demo guards: access code, per-person AI rate limit, daily AI cap falling back to offline, photo size and type limits, allowed event names and answers (no free text), https-only feedback link.
- Privacy: the AI never receives the person's name or diagnosis, and the real name is restored in the plan.
- Morning 🟢 → Evening 🔴 flip repeatability at Gardens by the Bay.
- Verification Gate blocking hallucinated `fact_id`s and invented quiet rooms.
- Community reviews upgrading `unknown` gaps without ever overwriting `verified` facts, and survey continuity memory passing into the Visit guide.

---

## How CalmOut decides colours

Every sensory item is coloured by **looking up one cell in a fixed grid**. No formula and no AI decide it. The row is how much the item bothers the person (1–5); the column is how strong it is at the place right now (0–3).

| Bothers them ↓ · Place level → | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| **1** 😄 Doesn't bother them | 🟢 | 🟢 | 🟢 | 🟢 |
| **2** 🙂 Slightly | 🟢 | 🟢 | 🟢 | 🟠 |
| **3** 😐 Sometimes too much | 🟢 | 🟢 | 🟠 | 🔴 |
| **4** 😟 Often too much | 🟢 | 🟠 | 🔴 | 🔴 |
| **5** 😣 Always too much | 🟢 | 🟠 | 🔴 | 🔴 |

- 🟢 **All good** · 🟠 **Easy with support** · 🔴 **Plan ahead** · ⚪ **Still checking**
- The app always shows a status as an **icon and a word** (✓ All good, ◐ Easy with support, ⚑ Plan ahead, ⋯ Still checking), never colour alone.
- If the place level is **not confirmed**, the item is always ⚪ grey ("Still checking"). CalmOut never guesses it.
- These colours are reserved for status. Purple means **Optional** in the Visit guide. Quiet spots and breaks use a solid green-border card. Everything else in the app is teal, sand or ink.
- The whole venue shows as **"Likely too much"** when 3 or more non-optional items are red. Amber never counts towards this.

### The 1–5 scale

| | Label | |
|---|---|---|
| 1 | Doesn't bother them | 😄 |
| 2 | Slightly | 🙂 |
| 3 | Sometimes too much | 😐 |
| 4 | Often too much | 😟 |
| 5 | Always too much | 😣 |

When someone uses the app for themselves, "them" reads as "me". What a person **loves or seeks** is a separate question, not part of this scale.

**Condition presets.** Choosing a condition fills in starting values between 2 and 4 (never 5) as a **draft** the user checks and confirms. With several conditions, each item takes the highest preset value. Only the user can choose 5, and the user's own answers always win over presets. The Autism and ADHD presets in this demo are assumptions from general public information, not clinical advice. AI auto-fill drafts are also capped at 4.

**Old profiles.** Profiles saved on the earlier 1–3 scale are converted once, on the user's device: 1 → 1, 2 → 3, 3 → 5. The app then asks the user to check their answers.

### How support level affects the plan

Support level **never changes colours**. It changes the Visit guide. Each area takes the colour of its worst item.

| Support level | Amber areas | Red areas |
|---|---|---|
| **Gentle** | Included, with a tip naming what to expect and a matching helper | Optional, with the nearest quiet spot |
| **Steady** | Marked optional, with a quiet break added after | Optional, with a quiet break added after |
| **High** | Left out where possible ("Left out for comfort today") | Left out where possible |

At **High** support, every place shows the nearest quiet spot. If every area would be left out, they all stay in, marked optional. Break steps only point to quiet spots recorded in `data/venues.json`.

---

## Local Run & Google Cloud Run Deploy

```bash
pip install -r requirements.txt
cp .env.example .env   # add GEMINI_API_KEY locally (never commit .env!)
uvicorn src.app:app --reload --port 8080
```

Deploy to **Google Cloud Run** for demand testing (no AI key: the app runs fully on its own
built-in wording, so there is no AI cost and nothing typed leaves your server):
```bash
gcloud run deploy calmout \
  --source . \
  --region asia-southeast1 \
  --allow-unauthenticated \
  --max-instances 1 \
  --set-env-vars CALMOUT_ACCESS_CODE=calm-2027,CALMOUT_FEEDBACK_URL=https://forms.gle/your-form
```

`--max-instances 1` keeps one server, so the AI limits and usage counts stay in one place. One
server is plenty for a test round.

**Later, to switch AI wording on:** add `--set-secrets GEMINI_API_KEY=GEMINI_API_KEY:latest`.
First use a **paid-tier** Gemini key (free-tier inputs may be used by Google to improve its
products) and set a **budget alert** in Google Cloud Billing.

Before sharing with testers, work through [DATA_REVIEW.md](DATA_REVIEW.md). All settings are
listed in `.env.example` and [DEMAND_TESTING.md](DEMAND_TESTING.md).

## License

MIT License — see [LICENSE](LICENSE).
