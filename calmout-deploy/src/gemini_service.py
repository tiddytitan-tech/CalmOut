"""Gemini integration for CalmOut.

Implements two strictly separated Gemini roles:
  1. Closed-World Free & Easy Planner (Google Search OFF): fed ONLY
     data/venues.json zones, facts, deterministic risk comparisons, and quiet
     spots, then audited by src/verification.py.
  2. Open-World Scout (Google Search ON): researches new Singapore venues via
     Google Search Grounding and passes real groundingMetadata chunks into
     src/verification.py's Facility Firewall.
  3. Onboarding Draft Helper: converts plain-English input into a draft
     1-3 sensitivity profile (Autism + mild/moderate/high support level).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from src.scoring import (
    cap_draft_sensitivities,
    conditions_label,
    get_nearest_quiet_spot,
    normalize_conditions,
    validate_preferences,
)
from src.planning import SUPPORT_PLAN_RULES, apply_support_plan, zone_colours
from src.guards import DAILY_AI_BUDGET
from src.verification import verify_roadmap, verify_scout_result

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
# Hydrogen is the general-purpose model: cheaper and fast enough for wording.
# Neon (the reasoning flagship) and Flash-Lite are fallbacks. Set GEMINI_MODEL to change.
DEFAULT_MODEL = "gemini-4-hydrogen"
FALLBACK_MODELS = ("gemini-4-neon", "gemini-3.5-flash-lite")

# The person's name never leaves the server: Gemini sees this placeholder and the
# real name is put back into the finished plan here (see _restore_name).
NAME_PLACEHOLDER = "[NAME]"


def load_prompt(filename: str) -> str:
    return (PROMPTS_DIR / filename).read_text(encoding="utf-8")


def get_configured_model() -> str:
    return os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def is_gemini_configured() -> bool:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return bool(key and key != "your_key_here")


def _use_live_ai() -> bool:
    """True when a key is set and today's AI cap is not used up (counts one call)."""
    return is_gemini_configured() and DAILY_AI_BUDGET.try_spend()


def _restore_name(value: Any, name: str) -> Any:
    """Put the real name back wherever the AI wrote the placeholder."""
    if isinstance(value, str):
        return value.replace(NAME_PLACEHOLDER, name)
    if isinstance(value, list):
        return [_restore_name(v, name) for v in value]
    if isinstance(value, dict):
        return {k: _restore_name(v, name) for k, v in value.items()}
    return value


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _call_gemini_json(
    system_instruction: str,
    user_payload: str,
    use_google_search: bool = False,
) -> tuple[dict[str, Any], str, list[dict[str, str]]]:
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    client = genai.Client(api_key=api_key)

    primary = get_configured_model()
    candidates = [primary] + [m for m in FALLBACK_MODELS if m != primary]
    last_error: Exception | None = None

    for model_name in candidates:
        try:
            config_kwargs: dict[str, Any] = {
                "system_instruction": system_instruction,
                "temperature": 0.2,
                "response_mime_type": "application/json",
            }
            if use_google_search:
                config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]

            response = client.models.generate_content(
                model=model_name,
                contents=user_payload,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            parsed = _extract_json(response.text or "{}")

            grounding_chunks: list[dict[str, str]] = []
            if response.candidates:
                metadata = getattr(response.candidates[0], "grounding_metadata", None)
                chunks = getattr(metadata, "grounding_chunks", None) if metadata else None
                if chunks:
                    for ch in chunks:
                        web = getattr(ch, "web", None)
                        if web and getattr(web, "uri", None):
                            grounding_chunks.append(
                                {
                                    "title": getattr(web, "title", None) or "Web source",
                                    "url": web.uri,
                                }
                            )
            return parsed, model_name, grounding_chunks
        except Exception as exc:  # pragma: no cover
            last_error = exc
            continue

    raise RuntimeError(f"All Gemini models failed: {last_error}")


def _build_offline_grounded_roadmap(
    venue: dict[str, Any],
    prefs: dict[str, Any],
    scored: dict[str, Any],
    time_window: str,
) -> dict[str, Any]:
    """Succinct closed-world fallback ONLY when GEMINI_API_KEY is unset locally."""
    mode = prefs["mode"]
    name = "you" if mode == "self" else prefs["name"]
    helpers = prefs["helpers"] or ["Ear defenders", "5-min quiet break"]
    primary_helper = helpers[0]
    active_items = scored.get("items", [])

    items_by_zone: dict[str, list[dict[str, Any]]] = {}
    for item in active_items:
        items_by_zone.setdefault(item["zone_id"], []).append(item)

    conflicts = scored.get("conflicts", [])
    conflict_text = None
    if conflicts:
        c = conflicts[0]
        who = "You love" if mode == "self" else f"{name} loves"
        conflict_text = (
            f"{who} {c['matched_love']} — use {primary_helper.lower()} in {c['zone_name']} "
            f"and step out anytime."
        )

    prep = list(helpers[:3])

    steps: list[dict[str, Any]] = []
    for idx, zone in enumerate(venue.get("zones", []), start=1):
        z_items = items_by_zone.get(zone["id"], [])
        z_facts = [i["fact_id"] for i in z_items if i.get("fact_id")]
        if not z_facts and active_items:
            z_facts = [active_items[0]["fact_id"]]

        quiet_lookup = get_nearest_quiet_spot(venue, zone["id"])
        quiet_spot = quiet_lookup.get("quiet_spot")

        # Integrate helpers directly into concise, actionable prep + expectation cues
        z_id = zone["id"]
        if z_id == "gbtb_flower_dome":
            prep_action = "Light hoodie ready · no ear defenders needed yet."
            what_to_expect = "Bright, cool 23–25°C dome with wide calm paths."
            # The quiet 9–10 AM slot only applies to a morning visit
            timing_hint = "9–10 AM" if time_window == "morning" else ""
        elif z_id == "gbtb_cloud_forest":
            prep_action = f"Put on {primary_helper.lower()} & hoodie before doors open."
            what_to_expect = "Waterfall rush, dinosaur roars, mist every even hour."
            timing_hint = ""
        elif z_id == "gbtb_supertree_grove":
            if time_window == "evening":
                prep_action = f"Keep {primary_helper.lower()} on · stand near outer edge."
                what_to_expect = "Loud music & flashing lights at 7:45 PM & 8:45 PM."
                timing_hint = "7:45 & 8:45 PM"
            else:
                prep_action = "Sunglasses or cap for warm outdoor stroll."
                what_to_expect = "Open outdoor Supertree paths with no music shows."
                timing_hint = ""
        elif z_id == "np_library_zone":
            prep_action = "Head straight up North Wing lift to Level 4."
            what_to_expect = "Cool, quiet public library seating (closed Public Holidays)."
            timing_hint = "11 AM–9 PM"
        else:
            prep_action = f"Keep {primary_helper.lower()} handy near busy corridors."
            what_to_expect = (
                z_items[0]["detail"] if z_items else zone.get("description", "")
            )
            timing_hint = ""

        if mode == "caregiver":
            transition_warning = (
                f"5-min cue: 'Next is {zone['name']}. Want your {primary_helper.lower()} on first?'"
            )
        else:
            transition_warning = (
                f"Pause 30 seconds before {zone['name']} — put on {primary_helper.lower()} if helpful."
            )

        escape_option = (
            f"{quiet_spot['name']} ({quiet_spot.get('walk_estimate', 'short walk')})."
            if quiet_spot
            else "Step to the nearest quiet outdoor exit."
        )

        steps.append(
            {
                "step_number": idx,
                "zone_id": zone["id"],
                "zone_name": zone["name"],
                "timing_hint": timing_hint,
                "prep_action": prep_action,
                "what_to_expect": what_to_expect,
                "transition_warning": transition_warning,
                "escape_option": escape_option,
                "escape_quiet_spot_id": quiet_spot["id"] if quiet_spot else None,
                "cited_fact_ids": z_facts[:3],
            }
        )

    gaps = [
        f"{item['short_label']}: Not confirmed. {item.get('next_step', 'Ask staff.')}"
        for item in active_items
        if item["impact"]["color"] == "grey"
    ]

    return {
        "headline": f"Visit guide: {venue['name']}, {time_window}",
        "conflict_resolution": conflict_text,
        "prep_checklist": prep,
        "steps": steps,
        "honest_gaps": gaps,
    }


def generate_route_guide(
    venue: dict[str, Any],
    profile: dict[str, Any],
    scored: dict[str, Any],
    time_window: str,
) -> dict[str, Any]:
    prefs = validate_preferences(profile)
    system_prompt = load_prompt("route_guide.md")

    venue_context = {
        "venue_id": venue["id"],
        "venue_name": venue["name"],
        "time_window": time_window,
        "hours": venue.get("hours"),
        "zones": venue.get("zones", []),
        "quiet_spots": venue.get("quiet_spots", []),
        "facts": [
            {
                "fact_id": item["fact_id"],
                "zone_id": item["zone_id"],
                "sense_id": item["sense_id"],
                "present": item["present"],
                "location_intensity": item.get("location_intensity"),
                "user_sensitivity": item.get("user_sensitivity"),
                "grid_cell": item["impact"].get("grid_cell"),
                "is_potential_issue": item["impact"].get("is_potential_issue"),
                "short_label": item["short_label"],
                "detail": item["detail"],
                "tier": item["tier"],
                "impact_color": item["impact"]["color"],
                "next_step": item.get("next_step"),
            }
            for item in scored.get("items", [])
        ],
        "detected_conflicts": scored.get("conflicts", []),
        "zone_colours": zone_colours(scored, venue),
    }

    # Surface survey continuity memory visibly in the plan
    trip_memory = profile.get("trip_memory") or []
    memory_tags: list[str] = []
    for entry in trip_memory[:3]:
        for tag in entry.get("tags", []):
            if tag not in memory_tags:
                memory_tags.append(tag)

    user_payload = json.dumps(
        {
            "profile": {
                "mode": prefs["mode"],
                # Privacy: no real name and no diagnosis go to the AI. The plan only
                # needs the 1-5 sensitivities below.
                "name": NAME_PLACEHOLDER,
                "support_level": prefs["support_level"],
                "support_label": prefs["support_label"],
                "support_plan_rule": SUPPORT_PLAN_RULES.get(prefs["support_level"], ""),
                "sensitivities_1_to_5": prefs["sensitivities"],
                "helpers": prefs["helpers"],
                "loves": prefs["loves"],
                "remembered_from_past_outings": memory_tags,
            },
            "venue_context": venue_context,
        },
        indent=2,
    )

    if _use_live_ai():
        raw_roadmap, model_used, _ = _call_gemini_json(
            system_instruction=system_prompt,
            user_payload=user_payload,
            use_google_search=False,
        )
        raw_roadmap = _restore_name(raw_roadmap, prefs["name"])
        engine_mode = "live_gemini_closed_world"
    else:
        raw_roadmap = _build_offline_grounded_roadmap(
            venue=venue,
            prefs=prefs,
            scored=scored,
            time_window=time_window,
        )
        # Reflect remembered survey preferences directly in local preview steps too
        if memory_tags and raw_roadmap.get("steps"):
            top_mem = memory_tags[0]
            raw_roadmap["steps"][0]["prep_action"] = (
                f"{raw_roadmap['steps'][0].get('prep_action', '')} ({top_mem})."
            ).strip()
        model_used = "local-grounded-preview (live AI off or daily limit reached)"
        engine_mode = "local_preview"

    verified = verify_roadmap(raw_roadmap, venue)
    # Support level shapes the plan (optional zones, breaks, skips) in code,
    # after the Verification Gate, so the rules hold for any generator.
    shaped_roadmap = apply_support_plan(verified["roadmap"], venue, scored, prefs)
    return {
        "engine_mode": engine_mode,
        "model_used": model_used,
        "search_grounding": False,
        "memory_applied": memory_tags,
        "roadmap": shaped_roadmap,
        "audit": verified["audit"],
    }


def summarize_community_review(
    venue_name: str,
    sense_label: str,
    user_note: str,
    present: str,
    location_intensity: int,
    image_base64: str | None = None,
    image_mime_type: str | None = None,
) -> dict[str, Any]:
    """Use Gemini (multimodal text + optional image) to condense a user review.

    Never persists raw photos; returns only concise sensory takeaways + a 1-line
    environment-only photo summary for short attention spans.
    """
    has_photo = bool(image_base64)

    if _use_live_ai():
        import base64
        from google import genai
        from google.genai import types

        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        client = genai.Client(api_key=api_key)
        system_prompt = load_prompt("review_summary.md")

        parts: list[Any] = [
            (
                f"Venue: {venue_name}\n"
                f"Sensory item: {sense_label}\n"
                f"Visitor rating: present={present}, intensity={location_intensity}/3\n"
                f"Visitor note: {user_note or '(Photo only — no text note provided)'}\n"
                "Return strictly valid JSON."
            )
        ]
        if image_base64:
            raw_b64 = image_base64.split(",")[-1]
            img_bytes = base64.b64decode(raw_b64)
            parts.append(
                types.Part.from_bytes(
                    data=img_bytes,
                    mime_type=image_mime_type or "image/jpeg",
                )
            )

        primary = get_configured_model()
        candidates = [primary] + [m for m in FALLBACK_MODELS if m != primary]
        last_err: Exception | None = None
        for model_name in candidates:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=parts,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.2,
                        response_mime_type="application/json",
                    ),
                )
                parsed = _extract_json(response.text or "{}")
                return {
                    "engine_mode": "live_gemini_multimodal_review",
                    "model_used": model_name,
                    "short_summary": parsed.get("short_summary") or "Shared by a CalmOut family.",
                    "bullet_points": list(parsed.get("bullet_points", []))[:3],
                    "photo_summary": parsed.get("photo_summary") if has_photo else None,
                    "present": present,
                    "location_intensity": 0 if present == "no" else max(1, min(3, int(location_intensity))),
                }
            except Exception as exc:  # pragma: no cover
                last_err = exc
                continue
        raise RuntimeError(f"Gemini review summarization failed: {last_err}")

    # Clean concise local fallback when GEMINI_API_KEY is unset
    clean_note = " ".join((user_note or "").strip().split())
    if clean_note:
        words = clean_note.split()
        short_summary = " ".join(words[:12]) + ("…" if len(words) > 12 else "")
        chunks = [c.strip() for c in re.split(r"[.,;!?]+", clean_note) if len(c.strip()) > 3]
        bullets = [" ".join(c.split()[:6]) for c in chunks[:3]] or [short_summary]
    else:
        short_summary = (
            f"Visitor reported calm conditions for {sense_label.lower()}."
            if present == "no"
            else f"Visitor flagged {sense_label.lower()} ({location_intensity}/3 intensity)."
        )
        bullets = [
            f"Intensity rated {location_intensity}/3" if present == "yes" else "Felt calm during visit",
            "Shared by a CalmOut visitor",
        ]

    photo_summary = (
        f"Photo attached showing the {sense_label.lower()} environment at {venue_name} (connect GEMINI_API_KEY for live vision analysis)."
        if has_photo
        else None
    )

    return {
        "engine_mode": "local_preview",
        "model_used": "local-review-preview",
        "short_summary": short_summary,
        "bullet_points": bullets,
        "photo_summary": photo_summary,
        "present": present,
        "location_intensity": 0 if present == "no" else max(1, min(3, int(location_intensity))),
    }


def scout_new_venue(venue_name: str, time_window: str = "morning") -> dict[str, Any]:
    if not is_gemini_configured():
        return {
            "engine_mode": "requires_api_key",
            "model_used": get_configured_model(),
            "search_grounding": True,
            "error": (
                "Open-World Search Grounding requires GEMINI_API_KEY to be set in "
                ".env or Cloud Run Environment Variables."
            ),
        }

    if not DAILY_AI_BUDGET.try_spend():
        return {
            "engine_mode": "daily_limit_reached",
            "model_used": get_configured_model(),
            "search_grounding": True,
            "error": "The research helper has reached today's limit. Please try again tomorrow.",
        }

    system_prompt = load_prompt("scout.md")
    user_payload = (
        f"Research sensory accessibility conditions for '{venue_name}' in Singapore "
        f"during the '{time_window}' time window. Return strictly valid JSON."
    )

    raw_scout, model_used, grounding_chunks = _call_gemini_json(
        system_instruction=system_prompt,
        user_payload=user_payload,
        use_google_search=True,
    )
    verified = verify_scout_result(raw_scout, grounding_chunks)
    return {
        "engine_mode": "live_gemini_open_world_scout",
        "model_used": model_used,
        "search_grounding": True,
        "result": verified,
    }


def draft_profile_from_text(
    description: str,
    mode: str = "caregiver",
    conditions: list[str] | None = None,
) -> dict[str, Any]:
    """Draft a profile from plain English. Values are capped at 4: only the user sets 5."""
    conds = normalize_conditions({"conditions": conditions or ["autism"]})
    if _use_live_ai():
        system_prompt = load_prompt("onboarding.md")
        raw, model_used, _ = _call_gemini_json(
            system_instruction=system_prompt,
            user_payload=(
                # Privacy: the diagnosis stays on the server; code adds it below.
                f"Mode: {mode}\nUser description: {description}"
            ),
            use_google_search=False,
        )
        raw["condition"] = conds[0]
        raw["conditions"] = conds
        raw["sensitivities"] = cap_draft_sensitivities(raw.get("sensitivities") or {})
        raw["scale_version"] = 2
        raw["is_draft"] = True
        return {
            "engine_mode": "live_gemini_onboarding",
            "model_used": model_used,
            "draft": raw,
        }

    lower = description.lower()
    support_level = "moderate"
    if any(k in lower for k in ("severe", "high support", "very sensitive")):
        support_level = "high"
    elif any(k in lower for k in ("mild", "gentle", "slight")):
        support_level = "mild"

    # Keyword draft on the 1-5 scale, capped at 4 (only the user can set 5)
    sensitivities = cap_draft_sensitivities({
        "sudden_noise": 4 if any(k in lower for k in ("noise", "loud", "roar", "sound")) else 1,
        "background_noise": 3 if any(k in lower for k in ("echo", "noise", "loud")) else 1,
        "loud_music": 4 if any(k in lower for k in ("music", "loud", "noise")) else 1,
        "crowds": 4 if any(k in lower for k in ("crowd", "busy", "queue")) else 1,
        "bright_flashing_lights": 4 if any(k in lower for k in ("flash", "bright", "light")) else 1,
        "dim_dark_spaces": 3 if "dark" in lower else 1,
        "cold_aircon": 3 if "cold" in lower else 1,
        "heat_humidity_mist": 3 if any(k in lower for k in ("hot", "heat", "humid", "mist")) else 1,
        "strong_smells": 3 if "smell" in lower else 1,
        "touch_contact": 4 if any(k in lower for k in ("touch", "wet", "damp")) else 1,
        "animals_closeup": 1,
        "transitions": 4 if any(k in lower for k in ("transition", "surprise", "change")) else 1,
    })
    helpers = ["Ear defenders", "5-min quiet break"]
    loves = ["Dinosaurs"] if "dinosaur" in lower else ["Calm walks"]

    return {
        "engine_mode": "local_preview",
        "model_used": "local-keyword-preview",
        "draft": {
            "name": "Alex" if mode == "self" else "Ethan",
            "condition": conds[0],
            "conditions": conds,
            "support_level": support_level,
            "sensitivities": sensitivities,
            "scale_version": 2,
            "is_draft": True,
            "helpers": helpers,
            "loves": loves,
        },
    }
