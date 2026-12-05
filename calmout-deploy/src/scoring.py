"""Deterministic sensory preference comparison & 0ms quiet-spot lookup.

Compares a user's Personalisation Preferences:
  - condition: strictly 'autism' for this demo
  - support_level: 'mild' (Gentle support) | 'moderate' (Steady support) | 'high' (High sensory support)
  - sensitivities: 1-3 scale per sensory issue (1=Low/No issue, 2=Moderate, 3=High)

Against each location's sensory variables:
  - location_intensity: 0 (not present) | 1 (mild) | 2 (moderate) | 3 (intense) | None (unknown)

All colour & risk logic runs in pure deterministic code — never in Gemini —
so results are instant (0ms), explainable, and 100% consistent.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "venues.json"

VALID_TIME_WINDOWS = ("morning", "afternoon", "evening")
ALLOWED_CONDITIONS = ("autism",)
SUPPORT_MULTIPLIERS: dict[str, float] = {
    "mild": 0.85,
    "moderate": 1.2,
    "high": 1.8,
}
SUPPORT_LABELS: dict[str, str] = {
    "mild": "Gentle support (Mild)",
    "moderate": "Steady support (Moderate)",
    "high": "High sensory support (Intensive)",
}
ISSUE_RISK_THRESHOLD = 3.5

# Backward-compatible mapping if legacy string ratings are passed
LEGACY_RATING_TO_SCALE = {
    "love_it": 1,
    "okay": 1,
    "too_much": 3,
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
    """Coerce a user sensitivity value into the strict integer range 1..3."""
    if isinstance(raw_value, bool):
        return 3 if raw_value else 1
    if isinstance(raw_value, (int, float)):
        val = int(round(raw_value))
        return max(1, min(3, val))
    if isinstance(raw_value, str):
        stripped = raw_value.strip().lower()
        if stripped in LEGACY_RATING_TO_SCALE:
            return LEGACY_RATING_TO_SCALE[stripped]
        if stripped.isdigit():
            return max(1, min(3, int(stripped)))
    return 1


def validate_preferences(profile: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize user personalisation preferences.

    Enforces demo scope rules:
      - condition MUST be 'autism'
      - support_level MUST be 'mild', 'moderate', or 'high'
      - each sensitivity MUST be on the 1-3 scale
    """
    condition = str(profile.get("condition", "autism")).strip().lower()
    if condition not in ALLOWED_CONDITIONS:
        raise ValueError(
            f"Condition '{condition}' is not enabled in this demo. "
            "Only 'autism' is supported."
        )

    support_level = str(profile.get("support_level", "moderate")).strip().lower()
    if support_level not in SUPPORT_MULTIPLIERS:
        raise ValueError(
            f"Invalid support_level '{support_level}'. "
            "Expected one of: mild, moderate, high."
        )

    raw_map = profile.get("sensitivities") or profile.get("ratings") or {}
    normalized_sensitivities = {
        sense_id: normalize_sensitivity_value(val)
        for sense_id, val in raw_map.items()
    }

    return {
        "mode": "self" if profile.get("mode") == "self" else "caregiver",
        "name": (profile.get("name") or ("Alex" if profile.get("mode") == "self" else "Ethan")).strip(),
        "condition": condition,
        "support_level": support_level,
        "support_label": SUPPORT_LABELS[support_level],
        "support_multiplier": SUPPORT_MULTIPLIERS[support_level],
        "sensitivities": normalized_sensitivities,
        "helpers": list(profile.get("helpers", [])),
        "loves": list(profile.get("loves", [])),
    }


def compare_sensory_variable(
    fact: dict[str, Any],
    user_sensitivity: int,
    support_level: str = "moderate",
    condition: str = "autism",
    person_name: str = "Ethan",
    mode: str = "caregiver",
) -> dict[str, Any]:
    """Deterministically compare a user's preference (1-3 + Autism support level)
    against a location's sensory variable (intensity 0-3).

    Returns colour ('green' | 'red' | 'grey'), boolean is_potential_issue,
    numeric risk_score, and a plain-English explanation.
    """
    if condition not in ALLOWED_CONDITIONS:
        raise ValueError(f"Unsupported condition '{condition}'. Only 'autism' is enabled.")
    if support_level not in SUPPORT_MULTIPLIERS:
        raise ValueError(f"Unsupported support_level '{support_level}'.")

    present = fact.get("present", "unknown")
    tier = fact.get("tier", "unknown")
    loc_intensity = fact.get("location_intensity")
    sens = normalize_sensitivity_value(user_sensitivity)
    multiplier = SUPPORT_MULTIPLIERS[support_level]
    subject = "you" if mode == "self" else (person_name or "them")

    # Unknown is NEVER guessed regardless of sensitivity or severity
    if present == "unknown" or tier == "unknown" or loc_intensity is None:
        return {
            "color": "grey",
            "status": "unknown",
            "is_potential_issue": None,
            "risk_score": None,
            "location_intensity": None,
            "user_sensitivity": sens,
            "support_level": support_level,
            "impact_label": "Not confirmed",
            "yes_no_badge": "Not confirmed",
            "optional_zone": False,
            "comparison_note": "Location sensory level is not confirmed — CalmOut never guesses.",
        }

    yes_no_badge = "Yes" if present == "yes" else "No"

    # Not present at this time window -> always calm / not a problem
    if present == "no" or loc_intensity == 0:
        return {
            "color": "green",
            "status": "not_a_problem",
            "is_potential_issue": False,
            "risk_score": 0.0,
            "location_intensity": 0,
            "user_sensitivity": sens,
            "support_level": support_level,
            "impact_label": f"Not a problem — calm for {subject}",
            "yes_no_badge": yes_no_badge,
            "optional_zone": False,
            "comparison_note": "Sensory variable is not active during this time window.",
        }

    # User rated this sense 1/3 (Low / No issue) -> not a problem for them specifically
    if sens == 1:
        return {
            "color": "green",
            "status": "not_a_problem",
            "is_potential_issue": False,
            "risk_score": round(loc_intensity * 0.5, 2),
            "location_intensity": int(loc_intensity),
            "user_sensitivity": sens,
            "support_level": support_level,
            "impact_label": f"Not a problem for {subject}",
            "yes_no_badge": yes_no_badge,
            "optional_zone": False,
            "comparison_note": (
                f"Location intensity {loc_intensity}/3, rated 1/3 (no issue) in {subject}'s preferences."
            ),
        }

    # Compare user sensitivity (2-3) x location intensity (1-3) x Autism support multiplier
    risk_score = round(sens * int(loc_intensity) * multiplier, 2)
    is_issue = risk_score >= ISSUE_RISK_THRESHOLD
    is_opt = bool(fact.get("optional_zone", False))

    if is_issue:
        label = (
            f"Optional issue for {subject}"
            if is_opt
            else f"Potential issue for {subject}"
        )
        return {
            "color": "red",
            "status": "potential_issue",
            "is_potential_issue": True,
            "risk_score": risk_score,
            "location_intensity": int(loc_intensity),
            "user_sensitivity": sens,
            "support_level": support_level,
            "impact_label": label,
            "yes_no_badge": yes_no_badge,
            "optional_zone": is_opt,
            "comparison_note": (
                f"Location intensity {loc_intensity}/3 × sensitivity {sens}/3 "
                f"({SUPPORT_LABELS[support_level]}) → risk {risk_score} (≥ {ISSUE_RISK_THRESHOLD})."
            ),
        }

    return {
        "color": "green",
        "status": "not_a_problem",
        "is_potential_issue": False,
        "risk_score": risk_score,
        "location_intensity": int(loc_intensity),
        "user_sensitivity": sens,
        "support_level": support_level,
        "impact_label": f"Manageable for {subject}",
        "yes_no_badge": yes_no_badge,
        "optional_zone": False,
        "comparison_note": (
            f"Location intensity {loc_intensity}/3 × sensitivity {sens}/3 "
            f"({SUPPORT_LABELS[support_level]}) → risk {risk_score} (< {ISSUE_RISK_THRESHOLD})."
        ),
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

    def _sort_key(item: dict[str, Any]) -> tuple[int, int, float, str]:
        color = item["impact"]["color"]
        opt = 1 if item["impact"].get("optional_zone") else 0
        priority = {"red": 0, "green": 1, "grey": 2}.get(color, 3)
        risk = -(item["impact"].get("risk_score") or 0.0)
        return (priority, opt, risk, item["sense_id"])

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
    unknown_count = sum(1 for f in scored_facts if f["impact"]["color"] == "grey")

    verified_count = sum(1 for f in scored_facts if f.get("tier") == "verified")
    reported_count = sum(1 for f in scored_facts if f.get("tier") == "reported")
    ai_estimate_count = sum(1 for f in scored_facts if f.get("tier") == "ai_estimate")

    cumulative_risk = round(
        sum(
            (f["impact"]["risk_score"] or 0.0)
            for f in scored_facts
            if f["impact"]["color"] == "red" and not f["impact"].get("optional_zone")
        ),
        2,
    )

    subject = "you" if prefs["mode"] == "self" else prefs["name"]
    # High sensory support lowers the core-issue threshold to reflect sensory-bucket stacking
    high_load_core_cutoff = 2 if prefs["support_level"] == "high" else 3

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
    elif red_core_count >= high_load_core_cutoff:
        overall = {
            "level": "likely_too_much",
            "color": "red",
            "headline": f"Likely too much for {subject} in the {tw}",
            "detail": (
                f"{red_core_count} core sensory issue(s) active in the {tw} "
                f"(Autism · {prefs['support_label']}). Switch to Morning or plan a short escape-ready visit."
            ),
        }
    elif red_core_count >= 1 or red_optional_count >= 1:
        overall = {
            "level": "manageable_with_plan",
            "color": "green",
            "headline": f"Good fit for {subject} in the {tw} with a simple plan",
            "detail": (
                f"{green_count} sensory variables are not a problem in the {tw}. "
                f"{red_total_count} potential issue(s) can be paced early, timed around, or skipped."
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
            "support_level": prefs["support_level"],
            "support_label": prefs["support_label"],
            "support_multiplier": prefs["support_multiplier"],
            "risk_threshold": ISSUE_RISK_THRESHOLD,
            "cumulative_core_risk": cumulative_risk,
        },
        "overall": overall,
        "counts": {
            "total": len(scored_facts),
            "green": green_count,
            "red": red_total_count,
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
