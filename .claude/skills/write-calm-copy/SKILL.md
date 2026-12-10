---
name: write-calm-copy
description: Write or review any user-facing CalmOut text (UI labels, buttons, cards, Visit guide sections, Quiet Card, error messages, AI prompts in prompts/*.md) so it is calm, literal, short and right for autistic users and caregivers. Use whenever adding or changing text people will read in the app.
---

# Calm copy for CalmOut

Readers may be anxious, overloaded, or reading over someone's shoulder mid-outing.

## Style
- **Short.** One idea per line. Prefer 4–10 words. Respect hard limits:
  - headline: 10 words
  - prep_action: 10 words
  - what_to_expect: 14 words
  - transition_warning: 14 words
  - escape_option: 12 words
  - short_label: 8 words
  - review summary: 12 words
  - review bullets: 6 words each
- **Literal and concrete.** Say "Loud music at 7:45 PM", not "it can get lively". Give times,
  places and floors.
- **Calm.** No exclamation marks, alarm words ("danger", "warning!", "avoid at all costs"), sarcasm,
  idioms or jokes that rely on non-literal reading.
- **Non-medical.** Say "sensory needs" and "support level", not "symptoms", "severity" or
  "disorder". It is a planning aid, not medical advice.
- **Respectful.** Use "autistic person" or "the user" as the app already does. Never talk down to
  anyone.
- **Honest.** Never make something sound more certain than its tier. Unknown items say "Not
  confirmed" plus a next step.
- **Spelling:** British/Singapore (colour, personalise, centre).
- **Status words are fixed:** All good · Easy with support · Plan ahead · Still checking ·
  Optional. Always show them with their icon (`statusPill()`), never as a colour alone, and don't
  name colours ("amber", "red") in user-facing text.

## Two voices (the login role decides which)
- `caregiver`: third person with the person's name, plus a gentle script to say aloud.
  Example: *"5-min cue: 'Next is Cloud Forest. Want your ear defenders on first?'"*
- `self`: second person, a calm self-cue.
  Example: *"Pause 30 seconds before Cloud Forest. Ear defenders on if helpful."*

## Helpers
Build the person's own helpers (ear defenders, hoodie, countdown, sunglasses) straight into the
action. Don't give generic advice.

## When editing prompts (`prompts/*.md`)
Keep the strict-JSON output schema and the grounding rules intact. Copy changes only. If a field
changes, update the parser in `src/gemini_service.py` and the frontend renderer in
`src/static/app.js`.
