"""CalmOut FastAPI Backend Server (Cloud Run Ready).

Serves:
  - CalmOut mobile-first web UI (src/static/)
  - Preferences personalisation validation (Autism and/or ADHD, mild/moderate/high support, 1-5 scale)
  - Condition preset drafts (2-4, highest per sense, user choices always win)
  - Deterministic comparison engine & 0ms 'Too much' quiet-spot endpoints
  - Closed-World Gemini Visit guide + Verification Gate
  - Open-World Gemini Venue Scout (Google Search Grounding)
  - Plain-English Profile Onboarding helper
  - Demo-testing guards: optional access code, AI rate limit and daily cap (src/guards.py)
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from src.gemini_service import (
    draft_profile_from_text,
    generate_route_guide,
    get_configured_model,
    is_gemini_configured,
    scout_new_venue,
    summarize_community_review,
)
from src.guards import (
    AI_PATHS,
    AI_RATE_LIMITER,
    ALLOWED_IMAGE_MIME_TYPES,
    MAX_IMAGE_BASE64_CHARS,
    OPEN_API_PATHS,
    access_code_ok,
    access_code_required,
    client_ip,
)
from src.scoring import (
    get_nearest_quiet_spot,
    get_venue_by_id,
    load_dataset,
    score_venue,
    build_preset_draft,
    validate_preferences,
)

try:
    from dotenv import load_dotenv

    load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env", override=True)
except ImportError:
    pass

STATIC_DIR = Path(__file__).resolve().parent / "static"
DATASET = load_dataset()

app = FastAPI(
    title="CalmOut API",
    description="Personalised sensory readiness and closed-world Gemini visit planning.",
    version="2.0.0",
)

@app.middleware("http")
async def demo_guards(request: Request, call_next):
    """Access code (if set) on /api/*, and a per-person limit on the AI endpoints."""
    path = request.url.path
    if path.startswith("/api/") and path not in OPEN_API_PATHS:
        if not access_code_ok(request.headers.get("x-access-code")):
            return JSONResponse(
                status_code=401,
                content={"detail": "Please enter the access code.", "code": "access_code"},
            )
        if path in AI_PATHS and request.method == "POST":
            ip = client_ip(request.headers, request.client.host if request.client else None)
            if not AI_RATE_LIMITER.allow(ip):
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Lots of requests just now. Please wait a minute and try again.",
                        "code": "rate_limited",
                    },
                )
    return await call_next(request)


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ProfilePayload(BaseModel):
    mode: Literal["self", "caregiver"] = "caregiver"
    name: str = Field(default="Ethan", max_length=60)
    # Demo scope: autism and ADHD are enabled; several can be chosen together.
    # `condition` is the old single-condition field, still accepted.
    condition: Literal["autism", "adhd"] | None = None
    conditions: list[Literal["autism", "adhd"]] = Field(default_factory=list)
    # The user's own 1-5 choices; these always win over condition presets.
    user_overrides: dict[str, int] = Field(default_factory=dict)
    support_level: Literal["mild", "moderate", "high"] = "moderate"
    # 1-5 sensitivity scale per sensory variable. Profiles without
    # scale_version 2 were saved on the old 1-3 scale and are converted.
    sensitivities: dict[str, int] = Field(default_factory=dict)
    scale_version: int = 1
    helpers: list[str] = Field(default_factory=list)
    loves: list[str] = Field(default_factory=list)
    trip_memory: list[dict[str, Any]] = Field(default_factory=list)


class ScoreRequest(BaseModel):
    venue_id: str
    time_window: Literal["morning", "afternoon", "evening"] = "morning"
    profile: ProfilePayload
    community_reports: dict[str, dict[str, Any]] = Field(default_factory=dict)


class QuietSpotRequest(BaseModel):
    venue_id: str
    zone_id: str | None = None


class RoadmapRequest(BaseModel):
    venue_id: str
    time_window: Literal["morning", "afternoon", "evening"] = "morning"
    profile: ProfilePayload
    community_reports: dict[str, dict[str, Any]] = Field(default_factory=dict)


class ReviewSummarizeRequest(BaseModel):
    venue_id: str
    fact_id: str
    sense_label: str = Field(min_length=2, max_length=80)
    user_note: str = Field(default="", max_length=800)
    present: Literal["yes", "no"] = "yes"
    location_intensity: int = Field(default=2, ge=0, le=3)
    image_base64: str | None = Field(default=None, max_length=MAX_IMAGE_BASE64_CHARS)
    image_mime_type: str | None = None

    @field_validator("image_mime_type")
    @classmethod
    def _allowed_image_type(cls, value: str | None) -> str | None:
        if value is not None and value.lower() not in ALLOWED_IMAGE_MIME_TYPES:
            raise ValueError("Photos must be JPEG, PNG or WebP")
        return value.lower() if value else value


class ScoutRequest(BaseModel):
    venue_name: str = Field(min_length=2, max_length=120)
    time_window: Literal["morning", "afternoon", "evening"] = "morning"


class OnboardingRequest(BaseModel):
    description: str = Field(min_length=5, max_length=600)
    mode: Literal["self", "caregiver"] = "caregiver"
    conditions: list[Literal["autism", "adhd"]] = Field(default_factory=lambda: ["autism"])


# Anonymous usage counts for demo testing: only these names, no identifiers.
EVENT_NAMES = frozenset({
    "profile_saved", "venue_checked", "guide_opened", "too_much_pressed",
    "report_added", "checkin_done", "feedback_opened", "would_use",
})


class EventRequest(BaseModel):
    name: str = Field(max_length=40)
    # Optional context, from fixed lists only (never free text):
    venue_id: str | None = Field(default=None, max_length=60)
    time_window: Literal["morning", "afternoon", "evening"] | None = None
    answer: Literal["yes", "maybe", "no"] | None = None


class PresetDraftRequest(BaseModel):
    conditions: list[Literal["autism", "adhd"]] = Field(min_length=1)
    user_overrides: dict[str, int] = Field(default_factory=dict)


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/sw.js")
def serve_service_worker() -> FileResponse:
    """Served from the site root so it can make the whole app work offline."""
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": "CalmOut",
        "gemini_configured": is_gemini_configured(),
        "configured_model": get_configured_model(),
        "venue_count": len(DATASET.get("venues", [])),
        "access_code_required": access_code_required(),
    }


@app.get("/api/bootstrap")
def bootstrap_data() -> dict[str, Any]:
    return {
        "supported_conditions": DATASET.get("supported_conditions", []),
        "support_levels": DATASET.get("support_levels", []),
        "sensitivity_scale": DATASET.get("sensitivity_scale", []),
        "sensitivity_scale_version": DATASET.get("sensitivity_scale_version", 2),
        "senses": DATASET.get("senses", []),
        "demo_profiles": DATASET.get("demo_profiles", {}),
        "venues": DATASET.get("venues", []),
        "gemini_configured": is_gemini_configured(),
        "configured_model": get_configured_model(),
        "access_code_required": access_code_required(),
        "feedback_url": get_feedback_url(),
    }


def get_feedback_url() -> str:
    """Link to the tester feedback form (CALMOUT_FEEDBACK_URL). Only https links are used."""
    url = os.getenv("CALMOUT_FEEDBACK_URL", "").strip()
    return url if re.match(r"^https://[^\s\"'<>]+$", url) else ""


@app.post("/api/event", status_code=204)
def event_endpoint(req: EventRequest) -> None:
    """Count one anonymous event. Logged as a single line; nothing about the person is kept."""
    if req.name not in EVENT_NAMES:
        raise HTTPException(status_code=400, detail="Unknown event")
    if req.venue_id is not None and not get_venue_by_id(DATASET, req.venue_id):
        raise HTTPException(status_code=400, detail="Unknown venue")
    if (req.answer is None) != (req.name != "would_use"):
        raise HTTPException(status_code=400, detail="Answer goes only with would_use")
    parts = [f"name={req.name}"]
    for key in ("venue_id", "time_window", "answer"):
        value = getattr(req, key)
        if value:
            parts.append(f"{key.replace('_id', '')}={value}")
    print("calmout_event " + " ".join(parts), flush=True)


@app.post("/api/preferences/validate")
def validate_preferences_endpoint(profile: ProfilePayload) -> dict[str, Any]:
    try:
        return {"valid": True, "normalized": validate_preferences(profile.model_dump())}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/preferences/preset")
def preset_draft_endpoint(req: PresetDraftRequest) -> dict[str, Any]:
    """Draft sensitivities from the chosen conditions. Nothing is saved here:
    the user reviews the draft and confirms it before it becomes their profile."""
    try:
        return build_preset_draft(
            conditions=list(req.conditions),
            supported_conditions=DATASET.get("supported_conditions", []),
            sense_ids=[s["id"] for s in DATASET.get("senses", [])],
            user_overrides=req.user_overrides,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/score")
def score_venue_endpoint(req: ScoreRequest) -> dict[str, Any]:
    venue = get_venue_by_id(DATASET, req.venue_id)
    if not venue:
        raise HTTPException(status_code=404, detail=f"Venue '{req.venue_id}' not found")
    try:
        return score_venue(
            venue=venue,
            profile=req.profile.model_dump(),
            time_window=req.time_window,
            senses_catalog=DATASET.get("senses", []),
            community_reports=req.community_reports,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/quiet-spot")
def quiet_spot_endpoint(req: QuietSpotRequest) -> dict[str, Any]:
    venue = get_venue_by_id(DATASET, req.venue_id)
    if not venue:
        raise HTTPException(status_code=404, detail=f"Venue '{req.venue_id}' not found")
    return get_nearest_quiet_spot(venue=venue, zone_id=req.zone_id)


@app.post("/api/roadmap")
def roadmap_endpoint(req: RoadmapRequest) -> dict[str, Any]:
    venue = get_venue_by_id(DATASET, req.venue_id)
    if not venue:
        raise HTTPException(status_code=404, detail=f"Venue '{req.venue_id}' not found")
    profile_dict = req.profile.model_dump()
    try:
        scored = score_venue(
            venue=venue,
            profile=profile_dict,
            time_window=req.time_window,
            senses_catalog=DATASET.get("senses", []),
            community_reports=req.community_reports,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        return generate_route_guide(
            venue=venue,
            profile=profile_dict,
            scored=scored,
            time_window=req.time_window,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini route generation failed: {exc}")


@app.post("/api/review/summarize")
def review_summarize_endpoint(req: ReviewSummarizeRequest) -> dict[str, Any]:
    venue = get_venue_by_id(DATASET, req.venue_id)
    if not venue:
        raise HTTPException(status_code=404, detail=f"Venue '{req.venue_id}' not found")
    try:
        return summarize_community_review(
            venue_name=venue["name"],
            sense_label=req.sense_label,
            user_note=req.user_note,
            present=req.present,
            location_intensity=req.location_intensity,
            image_base64=req.image_base64,
            image_mime_type=req.image_mime_type,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Review summarization failed: {exc}")


@app.post("/api/scout")
def scout_endpoint(req: ScoutRequest) -> dict[str, Any]:
    try:
        return scout_new_venue(venue_name=req.venue_name, time_window=req.time_window)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini scout failed: {exc}")


@app.post("/api/onboarding")
def onboarding_endpoint(req: OnboardingRequest) -> dict[str, Any]:
    try:
        return draft_profile_from_text(
            description=req.description, mode=req.mode, conditions=list(req.conditions)
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Onboarding draft failed: {exc}")


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    port = int(os.getenv("PORT", "8080"))
    uvicorn.run("src.app:app", host="0.0.0.0", port=port, reload=False)
