"""Verification Gate & Anti-Hallucination Firewall (Pure Code).

Enforces CalmOut's core technical guarantee: 'No source, no claim.'
  1. Closed-World Route Guide Verifier: checks every cited fact_id, zone_id,
     and escape_quiet_spot_id against data/venues.json. Any hallucinated ID
     is blocked, stripped, and logged in the audit report.
  2. Open-World Scout Classifier: inspects real grounding_chunks returned by
     Google Search Grounding to assign Verified / Reported / AI estimate /
     Not confirmed, and blocks AI from inventing safety facilities.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from src.scoring import get_nearest_quiet_spot

TRUSTED_OFFICIAL_DOMAINS = (
    "gardensbythebay.com.sg",
    "mandai.com",
    "nlb.gov.sg",
    "northpointcity.com.sg",
    "nex.com.sg",
    "gov.sg",
    "nparks.gov.sg",
    "science.edu.sg",
    "nhb.gov.sg",
    "saa.org.sg",
    "autism.org.sg",
    "rainbowcentre.org.sg",
    "sgenable.sg",
)

# Only ambient environmental senses may ever be marked 'ai_estimate'.
# Safety/facility/sensory-critical items without sources MUST stay 'unknown'.
AMBIENT_ESTIMABLE_SENSES = {
    "crowds",
    "cold_aircon",
    "heat_humidity_mist",
    "background_noise",
    "strong_smells",
}


def is_official_domain(url_or_title: str) -> bool:
    """Return True if a URL or domain title belongs to a trusted official domain."""
    if not url_or_title:
        return False
    candidate = url_or_title.strip().lower()
    host = urlparse(candidate).netloc or candidate
    host = host.split("/")[0].lstrip("www.")
    return any(
        host == domain or host.endswith(f".{domain}")
        for domain in TRUSTED_OFFICIAL_DOMAINS
    )


def verify_roadmap(
    raw_roadmap: dict[str, Any],
    venue: dict[str, Any],
) -> dict[str, Any]:
    """Validate a Gemini-generated roadmap strictly against venues.json.

    Any hallucinated fact_id, zone_id, or quiet_spot_id is stripped/replaced
    deterministically so no unverified claim or fake quiet room reaches the UI.
    """
    valid_facts = {f["fact_id"]: f for f in venue.get("facts", [])}
    valid_zones = {z["id"]: z for z in venue.get("zones", [])}
    valid_quiet_spots = {q["id"]: q for q in venue.get("quiet_spots", [])}

    blocked_fact_ids: list[str] = []
    blocked_zone_ids: list[str] = []
    blocked_quiet_spot_ids: list[str] = []
    verified_fact_ids_used: set[str] = set()
    all_cited_fact_ids: set[str] = set()

    cleaned_steps: list[dict[str, Any]] = []
    raw_steps = raw_roadmap.get("steps", [])

    for idx, step in enumerate(raw_steps, start=1):
        zone_id = step.get("zone_id")
        if zone_id not in valid_zones:
            if zone_id:
                blocked_zone_ids.append(str(zone_id))
            zone_id = venue["zones"][0]["id"] if venue.get("zones") else None

        zone_obj = valid_zones.get(zone_id) if zone_id else None

        # 1. Verify every cited fact_id against venues.json
        valid_cited: list[str] = []
        cited_sources: list[dict[str, Any]] = []
        for fid in step.get("cited_fact_ids", []):
            if fid in valid_facts:
                if fid not in valid_cited:
                    valid_cited.append(fid)
                    all_cited_fact_ids.add(fid)
                    fact_obj = valid_facts[fid]
                    if fact_obj.get("tier") == "verified":
                        verified_fact_ids_used.add(fid)
                    cited_sources.append(
                        {
                            "fact_id": fid,
                            "short_label": fact_obj.get("short_label"),
                            "tier": fact_obj.get("tier"),
                            "source_title": fact_obj.get("source_title"),
                            "source_url": fact_obj.get("source_url"),
                            "where_to_look": fact_obj.get("where_to_look"),
                            "reported_summary": fact_obj.get("reported_summary"),
                            "verified_date": fact_obj.get("verified_date"),
                            "reason": fact_obj.get("reason"),
                        }
                    )
            else:
                blocked_fact_ids.append(str(fid))

        # 2. Verify escape_quiet_spot_id against venue.quiet_spots (never allow fake quiet rooms)
        req_quiet_id = step.get("escape_quiet_spot_id")
        verified_quiet_spot = None
        escape_text = step.get("escape_option", "")

        if req_quiet_id and req_quiet_id in valid_quiet_spots:
            verified_quiet_spot = valid_quiet_spots[req_quiet_id]
        else:
            if req_quiet_id:
                blocked_quiet_spot_ids.append(str(req_quiet_id))
            fallback = get_nearest_quiet_spot(venue, zone_id)
            if fallback["found"]:
                verified_quiet_spot = fallback["quiet_spot"]
                escape_text = (
                    f"Head to {verified_quiet_spot['name']} "
                    f"({verified_quiet_spot['exact_location']})."
                )
            else:
                verified_quiet_spot = None
                escape_text = (
                    "No verified quiet room is confirmed here — step out to a quieter "
                    "exit or ask venue staff for a calm resting spot."
                )

        cleaned_steps.append(
            {
                "step_number": idx,
                "zone_id": zone_id,
                "zone_name": zone_obj["name"] if zone_obj else step.get("zone_name", venue["name"]),
                "timing_hint": step.get("timing_hint", ""),
                "prep_action": step.get("prep_action", ""),
                "is_optional": bool(step.get("is_optional", False)),
                "why_this_order": step.get("why_this_order", ""),
                "what_to_expect": step.get("what_to_expect", ""),
                "transition_warning": step.get("transition_warning", ""),
                "escape_option": escape_text,
                "escape_quiet_spot_id": (
                    verified_quiet_spot["id"] if verified_quiet_spot else None
                ),
                "escape_quiet_spot": verified_quiet_spot,
                "cited_fact_ids": valid_cited,
                "cited_sources": cited_sources,
            }
        )

    hallucinations_blocked = (
        len(blocked_fact_ids) + len(blocked_zone_ids) + len(blocked_quiet_spot_ids)
    )

    cleaned_roadmap = {
        "headline": raw_roadmap.get("headline", f"Calm visit plan for {venue['name']}"),
        "conflict_resolution": raw_roadmap.get("conflict_resolution"),
        "prep_checklist": list(raw_roadmap.get("prep_checklist", [])),
        "steps": cleaned_steps,
        "honest_gaps": list(raw_roadmap.get("honest_gaps", [])),
    }

    return {
        "roadmap": cleaned_roadmap,
        "audit": {
            "passed": hallucinations_blocked == 0,
            "grounding_status": (
                "verified_closed_world"
                if hallucinations_blocked == 0
                else "sanitized_hallucinations_blocked"
            ),
            "verified_source_count": len(verified_fact_ids_used),
            "total_cited_fact_count": len(all_cited_fact_ids),
            "blocked_fact_ids": blocked_fact_ids,
            "blocked_zone_ids": blocked_zone_ids,
            "blocked_quiet_spot_ids": blocked_quiet_spot_ids,
            "hallucinations_blocked": hallucinations_blocked,
        },
    }


def verify_scout_result(
    raw_scout: dict[str, Any],
    grounding_chunks: list[dict[str, str]],
) -> dict[str, Any]:
    """Classify Open-World Scout findings using real Google Search grounding chunks.

    Enforces the Facility Firewall:
      - No quiet spot is accepted without an official grounding chunk.
      - No fact becomes 'verified' without an official domain in grounding_chunks.
      - Safety/facility senses can NEVER be guessed as 'ai_estimate'.
    """
    official_chunks = [
        c
        for c in grounding_chunks
        if is_official_domain(c.get("title", "")) or is_official_domain(c.get("url", ""))
    ]
    has_official = len(official_chunks) > 0
    has_any_web = len(grounding_chunks) > 0

    blocked_facilities: list[str] = []
    verified_quiet_spots: list[dict[str, Any]] = []

    for spot in raw_scout.get("quiet_spots", []):
        source_hint = spot.get("source_hint", "")
        matched_chunk = None
        for chunk in official_chunks:
            if source_hint and (
                source_hint.lower() in chunk.get("title", "").lower()
                or chunk.get("title", "").lower() in source_hint.lower()
            ):
                matched_chunk = chunk
                break
        if not matched_chunk and official_chunks and is_official_domain(source_hint):
            matched_chunk = official_chunks[0]

        if matched_chunk:
            verified_quiet_spots.append(
                {
                    "id": f"scout_quiet_{len(verified_quiet_spots) + 1}",
                    "name": spot.get("name", "Quiet spot"),
                    "exact_location": spot.get("exact_location", "Check signage on arrival"),
                    "hours": spot.get("hours", "Check official hours"),
                    "tier": "verified",
                    "source_title": matched_chunk.get("title", "Official source"),
                    "source_url": matched_chunk.get("url", ""),
                }
            )
        else:
            blocked_facilities.append(spot.get("name", "Unverified quiet spot"))

    cleaned_facts: list[dict[str, Any]] = []
    for idx, fact in enumerate(raw_scout.get("facts", []), start=1):
        sense_id = fact.get("sense_id", "")
        suggested = fact.get("suggested_tier", "unknown")
        present = fact.get("present", "unknown")

        tier = "unknown"
        source_title = None
        source_url = None
        reason = None
        next_step = fact.get("next_step") or "Confirm with venue staff before visiting."

        if present == "unknown" or suggested == "unknown":
            present = "unknown"
            tier = "unknown"
        elif suggested == "official_candidate" and has_official:
            tier = "verified"
            source_title = official_chunks[0].get("title")
            source_url = official_chunks[0].get("url")
        elif suggested in ("official_candidate", "reported_candidate") and has_any_web:
            tier = "reported"
            source_title = grounding_chunks[0].get("title")
            source_url = grounding_chunks[0].get("url")
        elif (
            suggested == "ai_estimate"
            and sense_id in AMBIENT_ESTIMABLE_SENSES
            and fact.get("reason")
        ):
            tier = "ai_estimate"
            reason = fact.get("reason")
        else:
            # Guardrail: refuse to guess non-ambient or unsourced claims
            present = "unknown"
            tier = "unknown"

        cleaned_facts.append(
            {
                "fact_id": f"scout_fact_{idx}",
                "sense_id": sense_id,
                "present": present,
                "short_label": fact.get("short_label", sense_id),
                "detail": fact.get("detail", ""),
                "tier": tier,
                "source_title": source_title,
                "source_url": source_url,
                "reason": reason,
                "next_step": next_step if tier == "unknown" else None,
            }
        )

    return {
        "venue_name": raw_scout.get("venue_name", "Searched Venue"),
        "area": raw_scout.get("area", "Singapore"),
        "hours": raw_scout.get("hours", "Not confirmed"),
        "summary": raw_scout.get("summary", ""),
        "quiet_spots": verified_quiet_spots,
        "facts": cleaned_facts,
        "grounding_sources": grounding_chunks,
        "audit": {
            "official_sources_found": len(official_chunks),
            "total_web_sources_found": len(grounding_chunks),
            "blocked_unverified_facilities": blocked_facilities,
        },
    }
