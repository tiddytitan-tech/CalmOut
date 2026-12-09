"""Support level shapes the Free & Easy plan (pure deterministic code).

Support level never changes colours (see src/scoring.py COLOUR_GRID). It
changes the plan instead, applied here AFTER the Verification Gate, so the
rules hold whether the steps came from Gemini or the offline builder:

  Gentle (mild):   amber zones stay in, with a tip.
  Steady (moderate): amber zones are marked optional, with a break step after.
  High (high):     amber zones are left out where possible, and every step
                   shows the nearest quiet spot.

Red zones are always optional with a quiet spot, and at Steady they get a
break step after them too. At High they are left out where possible, since
they are harder than amber. "Where possible" means: if every zone would be
left out, they all stay in, marked optional.

Break steps only ever point at quiet spots recorded in venues.json.
"""

from __future__ import annotations

from typing import Any

from src.scoring import get_nearest_quiet_spot

COLOUR_RANK = {"grey": 0, "green": 1, "amber": 2, "red": 3}

SUPPORT_PLAN_RULES: dict[str, str] = {
    "mild": "Gentle support: amber areas stay in the plan, with a tip.",
    "moderate": "Steady support: amber areas are optional, with extra breaks.",
    "high": "High support: amber areas are left out where possible; quiet spot on every step.",
}


def zone_colours(scored: dict[str, Any], venue: dict[str, Any]) -> dict[str, str]:
    """Each zone takes the colour of its worst item (red > amber > green).

    Grey (not confirmed) items never make a zone worse; a zone with only grey
    items, or none, is grey.
    """
    colours = {z["id"]: "grey" for z in venue.get("zones", [])}
    for item in scored.get("items", []):
        zid = item.get("zone_id")
        if zid not in colours:
            continue
        colour = item["impact"]["color"]
        if colour == "grey":
            continue
        if COLOUR_RANK[colour] > COLOUR_RANK[colours[zid]]:
            colours[zid] = colour
    return colours


# Which of the person's own helpers suit each sense (matched by keyword; never invented)
SENSE_HELPER_KEYWORDS: dict[str, tuple[str, ...]] = {
    "sudden_noise": ("ear", "defender", "earbud", "headphone"),
    "background_noise": ("ear", "defender", "earbud", "headphone"),
    "loud_music": ("ear", "defender", "earbud", "headphone"),
    "bright_flashing_lights": ("sunglass", "cap", "hat"),
    "heat_humidity_mist": ("sunglass", "cap", "hat", "water", "fan"),
    "cold_aircon": ("hoodie", "jacket", "layer"),
    "touch_contact": ("hoodie", "jacket", "layer"),
    "crowds": ("break", "quiet", "fidget"),
    "transitions": ("countdown", "timer"),
}


def _amber_tip(zone_id: str, scored: dict[str, Any], prefs: dict[str, Any]) -> str:
    """'Manageable with support' tip naming what is amber here, plus a matching helper."""
    amber_items = [
        i for i in scored.get("items", [])
        if i.get("zone_id") == zone_id and i["impact"]["color"] == "amber"
    ]
    if not amber_items:
        return "Manageable with support."
    first = amber_items[0]
    label = first.get("short_label") or first.get("sense_id", "")
    helper = _helper(prefs, SENSE_HELPER_KEYWORDS.get(first.get("sense_id", ""), ()), "")
    tip = f"Manageable with support: {label.lower()}."
    return f"{tip} {helper} ready." if helper else tip


def _helper(prefs: dict[str, Any], keywords: tuple[str, ...], fallback: str) -> str:
    for helper in prefs.get("helpers") or []:
        if any(k in helper.lower() for k in keywords):
            return helper
    return fallback


def _break_step(
    venue: dict[str, Any],
    after_step: dict[str, Any],
    prefs: dict[str, Any],
) -> dict[str, Any]:
    zone_id = after_step.get("zone_id")
    quiet = get_nearest_quiet_spot(venue, zone_id)
    spot = quiet.get("quiet_spot") if quiet.get("found") else None
    break_helper = _helper(prefs, ("break", "timer", "countdown"), "5-min quiet break")
    is_self = prefs.get("mode") == "self"

    where = spot["name"] if spot else "a calmer area nearby"
    return {
        "step_type": "break",
        "zone_id": zone_id,
        "zone_name": "Quiet break",
        "timing_hint": "5–10 min",
        "prep_action": f"{break_helper} before moving on.",
        "what_to_expect": f"Rest at {where}. No rush.",
        "transition_warning": (
            "Take a breath. Carry on only when you feel ready."
            if is_self
            else f"'Break time, {prefs.get('name', 'buddy')}. We go on when you're ready.'"
        ),
        "escape_option": (
            f"{spot['name']} ({spot.get('walk_estimate', 'short walk')})."
            if spot
            else "No quiet room confirmed here. Step out to a calmer area."
        ),
        "escape_quiet_spot_id": spot["id"] if spot else None,
        "escape_quiet_spot": spot,
        "cited_fact_ids": [],
        "cited_sources": [],
        "zone_colour": None,
        "optional": False,
        "support_tip": None,
        "show_quiet_spot": True,
    }


def apply_support_plan(
    roadmap: dict[str, Any],
    venue: dict[str, Any],
    scored: dict[str, Any],
    prefs: dict[str, Any],
) -> dict[str, Any]:
    """Reshape verified plan steps according to the person's support level."""
    level = prefs.get("support_level", "moderate")
    colours = zone_colours(scored, venue)
    zone_steps = [dict(s) for s in roadmap.get("steps", []) if s.get("step_type") != "break"]
    for step in zone_steps:
        colour = colours.get(step.get("zone_id"), "grey")
        step["step_type"] = "zone"
        step["zone_colour"] = colour
        step["optional"] = False
        step["support_tip"] = None
        step["show_quiet_spot"] = level == "high"

    skipped: list[dict[str, Any]] = []
    if level == "high":
        kept = [s for s in zone_steps if s["zone_colour"] not in ("amber", "red")]
        if kept:
            for s in zone_steps:
                if s["zone_colour"] in ("amber", "red"):
                    skipped.append(
                        {
                            "zone_id": s.get("zone_id"),
                            "zone_name": s.get("zone_name"),
                            "zone_colour": s["zone_colour"],
                            "reason": "Left out for comfort. Try another time.",
                        }
                    )
            zone_steps = kept
        else:
            for s in zone_steps:
                s["optional"] = True
                s["support_tip"] = "Optional. Every area here may be hard today."

    steps: list[dict[str, Any]] = []
    breaks_added = 0
    for step in zone_steps:
        colour = step["zone_colour"]
        if colour == "red" and not step["optional"]:
            step["optional"] = True
            step["support_tip"] = "Optional. Skip it if today feels like too much."
        elif colour == "amber":
            tip = _amber_tip(step.get("zone_id"), scored, prefs)
            if level == "mild":
                step["support_tip"] = tip
            elif level == "moderate":
                step["optional"] = True
                step["support_tip"] = f"Optional, with a break after. {tip}"
        steps.append(step)

        if level == "moderate" and colour in ("amber", "red"):
            steps.append(_break_step(venue, step, prefs))
            breaks_added += 1

    for idx, step in enumerate(steps, start=1):
        step["step_number"] = idx

    shaped = dict(roadmap)
    shaped["steps"] = steps
    # Don't give advice for an area the plan has just left out
    conflict = shaped.get("conflict_resolution") or ""
    for z in skipped:
        if z.get("zone_name") and z["zone_name"] in conflict:
            shaped["conflict_resolution"] = (
                f"{z['zone_name']} is left out today for comfort. Try it another time."
            )
            break
    shaped["support_plan"] = {
        "support_level": level,
        "rule": SUPPORT_PLAN_RULES.get(level, ""),
        "zone_colours": colours,
        "skipped_for_comfort": skipped,
        "breaks_added": breaks_added,
        "quiet_spot_every_step": level == "high",
    }
    return shaped
