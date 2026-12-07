#!/usr/bin/env python3
"""CalmOut data integrity check for calmout-deploy/data/venues.json.

Enforces the information-tier rules ("no source, no claim") so that a
careless edit can never present a guess as fact. Run directly:

    python3 .claude/hooks/check_venues.py

or let Claude Code run it automatically after edits (see .claude/settings.json).
Exits 0 when clean, 2 with a list of problems otherwise.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
DATA = ROOT / "calmout-deploy" / "data" / "venues.json"

TIERS = {"verified", "reported", "ai_estimate", "unknown"}
TIME_WINDOWS = {"morning", "afternoon", "evening"}
# Must match AMBIENT_ESTIMABLE_SENSES in calmout-deploy/src/verification.py
AMBIENT_ESTIMABLE_SENSES = {
    "crowds", "cold_aircon", "heat_humidity_mist", "background_noise", "strong_smells",
}


def check(data: dict) -> list[str]:
    errs: list[str] = []
    sense_ids = {s["id"] for s in data.get("senses", [])}
    seen_facts: set[str] = set()
    seen_venues: set[str] = set()

    for v in data.get("venues", []):
        vid = v.get("id", "?")
        if vid in seen_venues:
            errs.append(f"duplicate venue id '{vid}'")
        seen_venues.add(vid)

        quiet_ids = set()
        for q in v.get("quiet_spots", []):
            qid = q.get("id", "?")
            quiet_ids.add(qid)
            qtier = q.get("tier")
            if qtier == "verified":
                if not q.get("source_url", "").startswith("http"):
                    errs.append(f"{vid}/{qid}: verified quiet spot needs a source_url")
            elif qtier == "reported":
                if not q.get("reported_summary"):
                    errs.append(f"{vid}/{qid}: reported quiet spot needs reported_summary")
            else:
                errs.append(
                    f"{vid}/{qid}: quiet spots must be 'verified' or 'reported', never guessed "
                    f"(got '{qtier}')"
                )
            for k in ("name", "exact_location", "hours"):
                if not q.get(k):
                    errs.append(f"{vid}/{qid}: quiet spot missing '{k}'")

        zone_ids = set()
        for z in v.get("zones", []):
            zid = z.get("id", "?")
            zone_ids.add(zid)
            nq = z.get("nearest_quiet_zone_id")
            if nq is not None and nq not in quiet_ids:
                errs.append(f"{vid}/{zid}: nearest_quiet_zone_id '{nq}' is not a quiet_spots id")

        for f in v.get("facts", []):
            fid = f.get("fact_id", "?")
            where = f"{vid}/{fid}"
            if fid in seen_facts:
                errs.append(f"{where}: duplicate fact_id")
            seen_facts.add(fid)
            tier = f.get("tier")
            present = f.get("present")
            intensity = f.get("location_intensity")

            if tier not in TIERS:
                errs.append(f"{where}: tier '{tier}' must be one of {sorted(TIERS)}")
            if f.get("zone_id") not in zone_ids:
                errs.append(f"{where}: zone_id '{f.get('zone_id')}' not in this venue's zones")
            if f.get("sense_id") not in sense_ids:
                errs.append(f"{where}: sense_id '{f.get('sense_id')}' is not one of the 12 senses")
            tws = f.get("time_windows") or []
            if not tws or not set(tws) <= TIME_WINDOWS:
                errs.append(f"{where}: time_windows must be a non-empty subset of {sorted(TIME_WINDOWS)}")
            for k in ("short_label", "detail"):
                if not f.get(k):
                    errs.append(f"{where}: missing '{k}'")

            if present not in ("yes", "no", "unknown"):
                errs.append(f"{where}: present must be yes/no/unknown")
            elif present == "unknown":
                if intensity is not None:
                    errs.append(f"{where}: present 'unknown' needs location_intensity null")
            elif present == "no":
                if intensity != 0:
                    errs.append(f"{where}: present 'no' needs location_intensity 0")
            elif intensity not in (1, 2, 3):
                errs.append(f"{where}: present 'yes' needs location_intensity 1-3")

            if tier == "verified":
                url = f.get("source_url", "")
                if not url.startswith("http") or not urlparse(url).netloc:
                    errs.append(f"{where}: 'verified' needs a real source_url")
                if not f.get("source_title"):
                    errs.append(f"{where}: 'verified' needs source_title")
                if not f.get("verified_date"):
                    errs.append(f"{where}: 'verified' needs verified_date (YYYY-MM-DD)")
                if present == "unknown":
                    errs.append(f"{where}: a 'verified' fact cannot be present 'unknown'")
            elif tier == "reported":
                if not f.get("reported_summary"):
                    errs.append(f"{where}: 'reported' needs reported_summary")
                if present == "unknown":
                    errs.append(f"{where}: a 'reported' fact cannot be present 'unknown'")
            elif tier == "ai_estimate":
                if not f.get("reason"):
                    errs.append(f"{where}: 'ai_estimate' needs a one-line reason")
                if f.get("sense_id") not in AMBIENT_ESTIMABLE_SENSES:
                    errs.append(
                        f"{where}: '{f.get('sense_id')}' may not be an ai_estimate; only ambient "
                        f"senses {sorted(AMBIENT_ESTIMABLE_SENSES)} can be. Use 'unknown' instead"
                    )
                if f.get("source_url"):
                    errs.append(f"{where}: 'ai_estimate' has a source_url; should it be verified/reported?")
            elif tier == "unknown":
                if present != "unknown":
                    errs.append(f"{where}: 'unknown' tier needs present 'unknown'")
                if not f.get("next_step"):
                    errs.append(f"{where}: 'unknown' needs a practical next_step")
    return errs


def main() -> int:
    # When run as a hook, only act on edits that touched venues.json.
    if not sys.stdin.isatty():
        try:
            payload = json.load(sys.stdin)
            path = (payload.get("tool_input") or {}).get("file_path", "")
            if path and not path.endswith("venues.json"):
                return 0
        except Exception:
            pass
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"venues.json could not be read as JSON: {exc}", file=sys.stderr)
        return 2
    errs = check(data)
    if errs:
        print("venues.json breaks CalmOut's information-tier rules:", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
        return 2
    print(f"venues.json OK ({sum(len(v.get('facts', [])) for v in data.get('venues', []))} facts checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
