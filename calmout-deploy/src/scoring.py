"""Deterministic sensory preference comparison & 0ms quiet-spot lookup.

Compares a user's Personalisation Preferences:
  - conditions: one or more of 'autism', 'adhd' (presets pre-fill a draft)
  - support_level: 'mild' (Gentle support) | 'moderate' (Steady support) | 'high' (High sensory support)
  - sensitivities: 1-5 scale per sensory issue (1 = Doesn't bother them ... 5 = Always too much)

Against each location's sensory variables:
  - location_intensity: 0 (not present) | 1 (mild) | 2 (moderate) | 3 (intense) | None (unknown)

Colours come from one lookup table (COLOUR_GRID), never from Gemini, so
results are instant (0ms), explainable, and 100% consistent.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "venues.json"

VALID_TIME_WINDOWS = ("morning", "afternoon", "evening")
ALLOWED_CONDITIONS = ("autism", "adhd")
CONDITION_LABELS: dict[str, str] = {"autism": "Autism", "adhd": "ADHD"}

# Condition presets pre-fill sensitivities as a DRAFT the user confirms.
# Presets stay between 2 and 4; only the user can choose 5 (or 1).
PRESET_MIN = 2
PRESET_MAX = 4
SUPPORT_LABELS: dict[str, str] = {
    "mild": "Gentle support (Mild)",
    "moderate": "Steady support (Moderate)",
    "high": "High sensory support (Intensive)",
}

# Colour lookup grid. Rows: user sensitivity 1-5. Columns: location intensity 0-3.
# This table is the ONLY thing that decides an item's colour (see README,
# "How CalmOut decides colours"). Support level does not change it.
COLOUR_GRID: dict[int, tuple[str, str, str, str]] = {
    1: ("green", "green", "green", "green"),
    2: ("green", "green", "green", "amber"),
    3: ("green", "green", "amber", "red"),
    4: ("green", "amber", "red", "red"),
    5: ("green", "amber", "red", "red"),
}
COLOUR_MEANINGS: dict[str, str] = {
    "green": "Not a problem",
    "amber": "Manageable with support",
    "red": "Potential issue",
    "grey": "Not confirmed",
}
SCALE_LABELS: dict[int, str] = {
    1: "Doesn't bother them",
    2: "Slightly",
    3: "Sometimes too much",
    4: "Often too much",
    5: "Always too much",
}
# Whole-venue verdict: this many non-optional red items make the venue red.
# Fixed for every support level; amber never counts towards it.
VENUE_RED_CORE_CUTOFF = 3

# Profiles saved before the 1-5 scale carry no scale_version (or 1).
SCALE_VERSION = 2
# Old 1-3 value -> new 1-5 value, applied once to old profiles.
LEGACY_SCALE_CONVERSION: dict[int, int] = {1: 1, 2: 3, 3: 5}

# Backward-compatible mapping if legacy string ratings are passed (new 1-5 scale)
LEGACY_RATING_TO_SCALE = {
    "love_it": 1,
    "okay": 1,
    "too_much": 5,
}


def load_dataset(path: Path | None = None) -> dict[str, Any]:
    """Load the single-source-of-truth venues.json dataset."""
    target = path or DATA_PATH
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_venue_by_id(dataset: dict[str, Any], venue_id: str) -> dict[str, Any] | None:
    """Return a venue dict by its ID, or None if not found."""
    for venue in dataset.get("venues", []):
        if venue.get("id") == venue_id:
            return venue
    return None


def normalize_sensitivity_value(raw_value: Any) -> int:
    """Coerce a user sensitivity value into the strict integer range 1..5."""
    if isinstance(raw_value, bool):
        return 5 if raw_value else 1
    if isinstance(raw_value, (int, float)):
        val = int(round(raw_value))
        return max(1, min(5, val))
    if isinstance(raw_value, str):
        stripped = raw_value.strip().lower()
        if stripped in LEGACY_RATING_TO_SCALE:
            return LEGACY_RATING_TO_SCALE[stripped]
        if stripped.isdigit():
            return max(1, min(5, int(stripped)))
    return 1


def is_legacy_scale_profile(profile: dict[str, Any]) -> bool:
    """True if a profile was saved on the old 1-3 scale and still needs converting.

    Old profiles have no scale_version (or 1). A profile with any value above 3
    cannot be on the old scale, so it is treated as already converted.
    """
    if int(profile.get("scale_version") or 1) >= SCALE_VERSION:
        return False
    raw_map = profile.get("sensitivities") or profile.get("ratings") or {}
    numeric = [v for v in raw_map.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return not any(v > 3 for v in numeric)


def convert_legacy_sensitivities(raw_map: dict[str, Any]) -> dict[str, int]:
    """Convert old 1-3 sensitivities to the 1-5 scale: 1 -> 1, 2 -> 3, 3 -> 5."""
    converted: dict[str, int] = {}
    for sense_id, val in raw_map.items():
        if isinstance(val, str) and val.strip().lower() in LEGACY_RATING_TO_SCALE:
            converted[sense_id] = LEGACY_RATING_TO_SCALE[val.strip().lower()]
            continue
        try:
            old = max(1, min(3, int(round(float(val)))))
        except (TypeError, ValueError):
            old = 1
        converted[sense_id] = LEGACY_SCALE_CONVERSION[old]
    return converted


def validate_preferences(profile: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize user personalisation preferences.

    Enforces demo scope rules:
      - conditions: one or more of ALLOWED_CONDITIONS (old single 'condition' accepted)
      - support_level MUST be 'mild', 'moderate', or 'high'
      - each sensitivity is on the 1-5 scale (old 1-3 profiles are converted)
    """
    conditions = normalize_conditions(profile)

    support_level = str(profile.get("support_level", "moderate")).strip().lower()
    if support_level not in SUPPORT_LABELS:
        raise ValueError(
            f"Invalid support_level '{support_level}'. "
            "Expected one of: mild, moderate, high."
        )

    raw_map = profile.get("sensitivities") or profile.get("ratings") or {}
    if is_legacy_scale_profile(profile):
        raw_map = convert_legacy_sensitivities(raw_map)
    normalized_sensitivities = {
        sense_id: normalize_sensitivity_value(val)
        for sense_id, val in raw_map.items()
    }

    return {
        "mode": "self" if profile.get("mode") == "self" else "caregiver",
        "name": (profile.get("name") or ("Alex" if profile.get("mode") == "self" else "Ethan")).strip(),
        "condition": conditions[0],
        "conditions": conditions,
        "conditions_label": conditions_label(conditions),
        "support_level": support_level,
        "support_label": SUPPORT_LABELS[support_level],
        "sensitivities": normalized_sensitivities,
        "scale_version": SCALE_VERSION,
        "helpers": list(profile.get("helpers", [])),
        "loves": list(profile.get("loves", [])),
    }


def normalize_conditions(profile: dict[str, Any]) -> list[str]:
    """Return the profile's conditions as a de-duplicated list of allowed ids.

    Accepts the new `conditions` list or the old single `condition` field.
    """
    raw = profile.get("conditions")
    if not raw:
        raw = [profile.get("condition") or "autism"]
    if isinstance(raw, str):
        raw = [raw]
    conditions: list[str] = []
    for item in raw:
        cid = str(item).strip().lower()
        if cid not in ALLOWED_CONDITIONS:
            allowed = ", ".join(ALLOWED_CONDITIONS)
            raise ValueError(
                f"Condition '{cid}' is not enabled in this demo. Choose from: {allowed}."
            )
        if cid not in conditions:
            conditions.append(cid)
    return conditions


def conditions_label(conditions: list[str]) -> str:
    """Human label such as 'Autism + ADHD'."""
    return " + ".join(CONDITION_LABELS.get(c, c) for c in conditions)


def build_condition_preset(
    conditions: list[str],
    supported_conditions: list[dict[str, Any]],
    sense_ids: list[str],
) -> dict[str, int]:
    """Combine condition presets into one draft.

    Each preset value is held between PRESET_MIN and PRESET_MAX (never 5).
    With several conditions, the highest value per sense wins. Senses a preset
    does not mention start at PRESET_MIN.
    """
    catalog = {c["id"]: c for c in supported_conditions}
    draft = {sid: PRESET_MIN for sid in sense_ids}
    for cid in conditions:
        preset = catalog.get(cid, {}).get("preset") or {}
        for sid in sense_ids:
            if sid in preset:
                value = max(PRESET_MIN, min(PRESET_MAX, int(preset[sid])))
                draft[sid] = max(draft[sid], value)
    return draft


def apply_user_overrides(preset: dict[str, int], user_overrides: dict[str, Any]) -> dict[str, int]:
    """The user's own choices (1-5) always replace preset values."""
    merged = dict(preset)
    for sid, val in (user_overrides or {}).items():
        merged[sid] = normalize_sensitivity_value(val)
    return merged


def build_preset_draft(
    conditions: list[str],
    supported_conditions: list[dict[str, Any]],
    sense_ids: list[str],
    user_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Draft sensitivities for the user to confirm, with where each value came from."""
    conds = normalize_conditions({"conditions": conditions})
    preset = build_condition_preset(conds, supported_conditions, sense_ids)
    overrides = {k: v for k, v in (user_overrides or {}).items() if k in sense_ids}
    merged = apply_user_overrides(preset, overrides)

    catalog = {c["id"]: c for c in supported_conditions}
    source: dict[str, str] = {}
    for sid in sense_ids:
        if sid in overrides:
            source[sid] = "you"
            continue
        setters = [
            CONDITION_LABELS.get(cid, cid)
            for cid in conds
            if sid in (catalog.get(cid, {}).get("preset") or {})
            and max(PRESET_MIN, min(PRESET_MAX, int(catalog[cid]["preset"][sid]))) == preset[sid]
        ]
        source[sid] = " + ".join(setters) if setters else "default"

    return {
        "is_draft": True,
        "conditions": conds,
        "conditions_label": conditions_label(conds),
        "preset": preset,
        "sensitivities": merged,
        "source": source,
        "scale_version": SCALE_VERSION,
    }


def cap_draft_sensitivities(values: dict[str, Any]) -> dict[str, int]:
    """AI or preset drafts may suggest 1-4 only; 5 is reserved for the user."""
    return {sid: min(PRESET_MAX, normalize_sensitivity_value(v)) for sid, v in values.items()}


def grid_colour(user_sensitivity: int, location_intensity: int) -> str:
    """Look up the colour for one sensitivity (1-5) and one location intensity (0-3)."""
    sens = max(1, min(5, int(user_sensitivity)))
    intensity = max(0, min(3, int(location_intensity)))
    return COLOUR_GRID[sens][intensity]


def compare_sensory_variable(
    fact: dict[str, Any],
    user_sensitivity: int,
    support_level: str = "moderate",
    condition: str = "autism",
    person_name: str = "Ethan",
    mode: str = "caregiver",
) -> dict[str, Any]:
    """Compare one location sensory variable against the person's sensitivity.

    The colour comes ONLY from COLOUR_GRID (sensitivity row x intensity column).
    Support level does not change the colour; it shapes the Free & Easy plan.
    Unknown intensity always returns grey and is never guessed.
    """
    if support_level not in SUPPORT_LABELS:
        raise ValueError(f"Unsupported support_level '{support_level}'.")

    present = fact.get("present", "unknown")
    tier = fact.get("tier", "unknown")
    loc_intensity = fact.get("location_intensity")
    sens = normalize_sensitivity_value(user_sensitivity)
    subject = "you" if mode == "self" else (person_name or "them")
    yes_no_badge = "Yes" if present == "yes" else "No"

    # Unknown is NEVER guessed regardless of sensitivity or support level
    if present == "unknown" or tier == "unknown" or loc_intensity is None:
        return {
            "color": "grey",
            "status": "unknown",
            "is_potential_issue": None,
            "grid_cell": None,
            "location_intensity": None,
            "user_sensitivity": sens,
            "support_level": support_level,
            "impact_label": "Not confirmed",
            "yes_no_badge": "Not confirmed",
            "optional_zone": False,
            "comparison_note": "Location sensory level is not confirmed — CalmOut never guesses.",
        }

    intensity = 0 if present == "no" else max(0, min(3, int(loc_intensity)))
    colour = grid_colour(sens, intensity)
    is_opt = bool(fact.get("optional_zone", False)) and colour == "red"
    cell_note = (
        f"Place intensity {intensity}/3 × sensitivity {sens}/5 "
        f"({SCALE_LABELS[sens]}) → {COLOUR_MEANINGS[colour]}."
    )

    if colour == "red":
        label = f"Optional issue for {subject}" if is_opt else f"Potential issue for {subject}"
        status = "potential_issue"
    elif colour == "amber":
        label = f"Manageable with support for {subject}"
        status = "manageable_with_support"
    elif intensity == 0:
        label = f"Not a problem — calm for {subject}"
        status = "not_a_problem"
    else:
        label = f"Not a problem for {subject}"
        status = "not_a_problem"

    return {
        "color": colour,
        "status": status,
        "is_potential_issue": colour == "red",
        "grid_cell": f"{sens}x{intensity}",
        "location_intensity": intensity,
        "user_sensitivity": sens,
        "support_level": support_level,
        "impact_label": label,
        "yes_no_badge": yes_no_badge,
        "optional_zone": is_opt,
        "comparison_note": cell_note,
    }


def _detect_conflicts(
    venue: dict[str, Any],
    scored_facts: list[dict[str, Any]],
    loves: list[str],
) -> list[dict[str, Any]]:
    """Detect conflicts between what the user loves and zones with red potential issues."""
    normalized_loves = [item.lower() for item in loves]
    zone_map = {z["id"]: z for z in venue.get("zones", [])}
    red_by_zone: dict[str, list[dict[str, Any]]] = {}
    for sf in scored_facts:
        if sf["impact"]["color"] == "red":
            red_by_zone.setdefault(sf["zone_id"], []).append(sf)

    conflicts: list[dict[str, Any]] = []
    for zone_id, red_items in red_by_zone.items():
        zone = zone_map.get(zone_id)
        if not zone:
            continue
        tags = [t.lower() for t in zone.get("tags", [])]
        matched_love = None
        for love in normalized_loves:
            for tag in tags:
                if tag in love or love in tag:
                    matched_love = love
                    break
            if matched_love:
                break
        if matched_love:
            conflicts.append(
                {
                    "zone_id": zone_id,
                    "zone_name": zone["name"],
                    "matched_love": matched_love.title(),
                    "red_fact_ids": [item["fact_id"] for item in red_items],
                    "red_labels": [item["short_label"] for item in red_items],
                }
            )
    return conflicts


def score_venue(
    venue: dict[str, Any],
    profile: dict[str, Any],
    time_window: str,
    senses_catalog: list[dict[str, Any]] | None = None,
    community_reports: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare all active location sensory variables against validated user preferences.

    Optional `community_reports` (keyed by fact_id) may ONLY upgrade 'unknown'
    items into 'reported' items — never overwrite 'verified' official facts.
    """
    tw = time_window if time_window in VALID_TIME_WINDOWS else "morning"
    prefs = validate_preferences(profile)
    reports_map = community_reports or {}

    sense_meta = {s["id"]: s for s in (senses_catalog or [])}
    zone_map = {z["id"]: z for z in venue.get("zones", [])}

    scored_facts: list[dict[str, Any]] = []
    for raw_fact in venue.get("facts", []):
        if tw not in raw_fact.get("time_windows", []):
            continue
        fact = dict(raw_fact)
        fid = fact["fact_id"]
        # Tier Integrity Rule:
        #  - On 'unknown' items, community reports upgrade the item to 'reported' and score it.
        #  - On 'verified' / 'reported' / 'ai_estimate' items, community reports attach as
        #    supplemental visitor feedback WITHOUT overwriting official verified facts/scores.
        if fid in reports_map:
            rep = reports_map[fid]
            if fact.get("tier") == "unknown":
                fact["tier"] = "reported"
                fact["present"] = rep.get("present", "yes")
                fact["location_intensity"] = rep.get("location_intensity", 2)
                fact["detail"] = rep.get("short_summary") or fact["detail"]
                fact["reported_summary"] = rep.get("short_summary")
                fact["report_bullets"] = rep.get("bullet_points", [])
                fact["photo_summary"] = rep.get("photo_summary")
                fact["verified_date"] = rep.get("date", "2026-12-05")
                fact["is_user_contributed"] = True
            else:
                fact["community_note"] = {
                    "short_summary": rep.get("short_summary"),
                    "bullet_points": rep.get("bullet_points", []),
                    "photo_summary": rep.get("photo_summary"),
                    "present": rep.get("present"),
                    "location_intensity": rep.get("location_intensity"),
                    "date": rep.get("date", "2026-12-05"),
                }

        sense_id = fact["sense_id"]
        user_sens = prefs["sensitivities"].get(sense_id, 1)
        impact = compare_sensory_variable(
            fact=fact,
            user_sensitivity=user_sens,
            support_level=prefs["support_level"],
            condition=prefs["condition"],
            person_name=prefs["name"],
            mode=prefs["mode"],
        )
        zone = zone_map.get(fact.get("zone_id", ""), {})
        scored_facts.append(
            {
                **fact,
                "sense_label": sense_meta.get(sense_id, {}).get("label", sense_id),
                "sense_short_label": sense_meta.get(sense_id, {}).get(
                    "short_label", sense_id
                ),
                "zone_name": zone.get("name", venue["name"]),
                "user_sensitivity": user_sens,
                "impact": impact,
            }
        )

    def _sort_key(item: dict[str, Any]) -> tuple[int, int, int, str]:
        color = item["impact"]["color"]
        opt = 1 if item["impact"].get("optional_zone") else 0
        priority = {"red": 0, "amber": 1, "green": 2, "grey": 3}.get(color, 4)
        sens = -(item["impact"].get("user_sensitivity") or 0)
        return (priority, opt, sens, item["sense_id"])

    scored_facts.sort(key=_sort_key)

    green_count = sum(1 for f in scored_facts if f["impact"]["color"] == "green")
    red_core_count = sum(
        1
        for f in scored_facts
        if f["impact"]["color"] == "red" and not f["impact"].get("optional_zone")
    )
    red_optional_count = sum(
        1
        for f in scored_facts
        if f["impact"]["color"] == "red" and f["impact"].get("optional_zone")
    )
    red_total_count = red_core_count + red_optional_count
    amber_count = sum(1 for f in scored_facts if f["impact"]["color"] == "amber")
    unknown_count = sum(1 for f in scored_facts if f["impact"]["color"] == "grey")

    verified_count = sum(1 for f in scored_facts if f.get("tier") == "verified")
    reported_count = sum(1 for f in scored_facts if f.get("tier") == "reported")
    ai_estimate_count = sum(1 for f in scored_facts if f.get("tier") == "ai_estimate")

    subject = "you" if prefs["mode"] == "self" else prefs["name"]
    if unknown_count >= max(3, len(scored_facts) // 2) and verified_count == 0:
        overall = {
            "level": "mostly_unconfirmed",
            "color": "grey",
            "headline": f"Mostly unconfirmed for {subject}",
            "detail": (
                "We never guess missing venue details. Check the verified quiet spot "
                "below and confirm key items before going."
            ),
        }
    elif red_core_count >= VENUE_RED_CORE_CUTOFF:
        overall = {
            "level": "likely_too_much",
            "color": "red",
            "headline": f"Likely too much for {subject} in the {tw}",
            "detail": (
                f"{red_core_count} core sensory issue(s) active in the {tw} "
                f"({prefs['conditions_label']} · {prefs['support_label']}). Switch to Morning or plan a short escape-ready visit."
            ),
        }
    elif red_total_count >= 1 or amber_count >= 1:
        overall = {
            "level": "manageable_with_plan",
            "color": "green",
            "headline": f"Good fit for {subject} in the {tw} with a simple plan",
            "detail": (
                f"{green_count} sensory variables are not a problem in the {tw}. "
                f"{red_total_count} potential issue(s) and {amber_count} manageable-with-support "
                "item(s) can be paced early, timed around, or skipped."
            ),
        }
    else:
        overall = {
            "level": "calm_fit",
            "color": "green",
            "headline": f"Calm match for {subject} in the {tw}",
            "detail": f"No active sensory issues detected for {subject} in the {tw}.",
        }

    conflicts = _detect_conflicts(venue, scored_facts, prefs["loves"])

    return {
        "venue_id": venue["id"],
        "venue_name": venue["name"],
        "time_window": tw,
        "computed_by": "deterministic_code",
        "preferences_applied": {
            "condition": prefs["condition"],
            "conditions": prefs["conditions"],
            "conditions_label": prefs["conditions_label"],
            "support_level": prefs["support_level"],
            "support_label": prefs["support_label"],
            "venue_red_core_cutoff": VENUE_RED_CORE_CUTOFF,
        },
        "overall": overall,
        "counts": {
            "total": len(scored_facts),
            "green": green_count,
            "red": red_total_count,
            "amber": amber_count,
            "red_core": red_core_count,
            "red_optional": red_optional_count,
            "unknown": unknown_count,
            "verified": verified_count,
            "reported": reported_count,
            "ai_estimate": ai_estimate_count,
        },
        "conflicts": conflicts,
        "items": scored_facts,
        "zones": venue.get("zones", []),
        "quiet_spots": venue.get("quiet_spots", []),
    }


def get_nearest_quiet_spot(
    venue: dict[str, Any],
    zone_id: str | None = None,
) -> dict[str, Any]:
    """0ms pure-code lookup for the 'Too much' emergency button.

    Never invents a quiet room: only returns spots explicitly recorded in
    venue['quiet_spots'] (preferring the active zone's nearest_quiet_zone_id).
    """
    quiet_spots = venue.get("quiet_spots", [])
    spot_map = {q["id"]: q for q in quiet_spots}
    zone_map = {z["id"]: z for z in venue.get("zones", [])}

    selected_zone = zone_map.get(zone_id) if zone_id else None
    chosen = None

    if selected_zone:
        nearest_id = selected_zone.get("nearest_quiet_zone_id")
        if nearest_id and nearest_id in spot_map:
            chosen = spot_map[nearest_id]

    if not chosen:
        for tier in ("verified", "reported"):
            for spot in quiet_spots:
                if spot.get("tier") == tier:
                    chosen = spot
                    break
            if chosen:
                break

    if not chosen:
        return {
            "found": False,
            "computed_by": "deterministic_code",
            "venue_id": venue["id"],
            "venue_name": venue["name"],
            "zone_name": selected_zone["name"] if selected_zone else None,
            "message": (
                "No verified quiet spot confirmed for this venue yet. "
                "Step out to the nearest shaded outdoor exit or ask Guest Services."
            ),
            "quiet_spot": None,
            "all_quiet_spots": [],
        }

    return {
        "found": True,
        "computed_by": "deterministic_code",
        "venue_id": venue["id"],
        "venue_name": venue["name"],
        "zone_name": selected_zone["name"] if selected_zone else None,
        "quiet_spot": chosen,
        "all_quiet_spots": quiet_spots,
    }
