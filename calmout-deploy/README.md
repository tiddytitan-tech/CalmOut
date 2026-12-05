# CalmOut

**CalmOut** helps autistic individuals and their parents/guardians know whether a place will feel comfortable or too much **for them specifically**, before they go—and builds a calm, **Free & Easy** step-by-step visit plan grounded strictly in verified sources.

> *Planning aid, not medical advice.*

---

## Key Features & User Journey

1. **Role Selection (`Parent / Guardian` or `For me`):** Adapts tone, cues, and emergency support for caregivers vs. independent autistic users.
2. **Profile & Preferences (`Autism` + Support Level + `1–3` Scale):**
   - Strictly scoped to **Autism** for this demo (`validate_preferences()` enforces `condition == "autism"`).
   - 3 nicely phrased support levels: **Gentle support** *(Mild)*, **Steady support** *(Moderate)*, **High sensory support** *(Intensive)*.
   - 12 sensory variables grouped into **4 expandable categories** (*Sound*, *Lights & Crowds*, *Comfort & Smells*, *Touch & Change*) rated on a `1–3` scale, persisted in `localStorage`.
3. **Interactive Singapore Map (`Gardens by the Bay` & `Northpoint City`):**
   - **Gardens by the Bay:** Watch **Morning 🟢** flip to **Evening 🔴** in `0ms` pure deterministic code (`user_sensitivity × location_intensity × support_multiplier`). Tap any item to view pinpointed live official sources (`✓ Verified`), caregiver notes (`👥 Caregiver report`), or succinct `✨ AI estimate` reasons.
   - **Northpoint City:** Demonstrates honest gap handling (**⚪ Not confirmed**, never guessed) paired with a verified quiet spot (**Yishun Public Library, Level 4 North Wing**).
4. **Multimodal Community Reviews on `⚪ Not confirmed` Items (`Gemini 4 Neon` Vision + Text):**
   - Tap any unconfirmed item to share a quick note and optional **photo**.
   - **Gemini 4 Neon** condenses long notes into 2–3 short bullet points and describes **only the sensory environment** in the photo (never faces; raw photos are never saved).
   - Upgrades the item live to `👥 Caregiver report`—while backend code guarantees community reports can **never** overwrite `✓ Verified` official facts.
5. **Closed-World `Free & Easy` Plan (`Gemini 4 Neon`, Google Search OFF):**
   - Opens seamlessly from the selected location on the map.
   - Calming SVG zone illustrations + integrated helper cues (`🎧 Ready`, `👀 Expect`, `💬 Cue`, `🌿 Quiet spot`) citing exact `fact_id`s from `data/venues.json`—checked by our **Verification Gate**.
6. **Zero-Question Emergency `"Too much"` Button:**
   - Reads the active live zone immediately (zero extra questions), shows the nearest verified quiet spot in `0ms`, and **auto-opens a warm, large-print Quiet Card**.
7. **After-Visit Check-in & Visible Continuity:**
   - Survey saves mood, optional sensory score adjustments, and *"Remember for next Free & Easy"* tags (`localStorage`)—visibly adapting the **Home** summary and the next **Free & Easy Plan** (`🧠 Adapted from your last survey`).

---

## Architecture & Prompt Showcase

```text
calmout/
├── Dockerfile                 # Single-container Google Cloud Run deploy
├── LICENSE                    # MIT License
├── .env.example               # Placeholder only (GEMINI_API_KEY never committed)
├── data/venues.json           # Single source of truth (zones, fact_id, nearest_quiet_zone_id)
├── prompts/
│   ├── route_guide.md         # Closed-world Free & Easy planner (Search OFF)
│   ├── review_summary.md      # Multimodal photo + text sensory summarizer
│   ├── onboarding.md          # Plain-English 1-3 preference draft helper
│   └── scout.md               # Open-world Search-Grounded scout
├── src/
│   ├── scoring.py             # 0ms deterministic 1-3 comparison + quiet-spot lookup
│   ├── verification.py        # Verification Gate + Facility Firewall
│   ├── gemini_service.py      # Gemini 4 Neon SDK integration
│   ├── app.py                 # FastAPI backend + static mobile-first UI
│   └── static/                # Warm, mobile-app-style frontend
└── tests/test_grounding.py    # 12 automated determinism & anti-hallucination tests
```

---

## How We Checked It

```bash
python -m unittest discover -s tests -v
```

**12/12 automated tests** verify:
- 2-venue demo scope (`gardens_by_the_bay` and `northpoint_city`) and `autism`-only validation.
- Deterministic `1–3` sensitivity × `0–3` location intensity × `mild`/`moderate`/`high` support comparisons.
- Morning 🟢 → Evening 🔴 flip repeatability at Gardens by the Bay.
- Verification Gate blocking hallucinated `fact_id`s and invented quiet rooms.
- Community reviews upgrading `unknown` gaps without ever overwriting `verified` facts, and survey continuity memory passing into Free & Easy plans.

---

## Local Run & Google Cloud Run Deploy

```bash
pip install -r requirements.txt
cp .env.example .env   # add GEMINI_API_KEY locally (never commit .env!)
uvicorn src.app:app --reload --port 8080
```

Deploy to **Google Cloud Run**:
```bash
gcloud run deploy calmout \
  --source . \
  --region asia-southeast1 \
  --allow-unauthenticated \
  --set-env-vars GEMINI_MODEL=gemini-4-neon \
  --set-secrets GEMINI_API_KEY=GEMINI_API_KEY:latest
```

## License

MIT License — see [LICENSE](LICENSE).
