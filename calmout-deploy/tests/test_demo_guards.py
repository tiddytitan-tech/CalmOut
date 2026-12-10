"""Demo-testing guards and privacy: access code, AI rate limit, daily cap, photo
limits, anonymous events, and that the AI never sees the person's name or diagnosis.

Uses a tiny in-process ASGI caller, so no extra test packages are needed.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import gemini_service, guards  # noqa: E402
from src.app import app  # noqa: E402
from src.scoring import get_venue_by_id, load_dataset, score_venue  # noqa: E402


def call(method: str, path: str, body: dict | None = None, headers: dict | None = None):
    """Send one request straight to the FastAPI app. Returns (status, json-or-None)."""
    raw = json.dumps(body).encode() if body is not None else b""
    hdrs = [(b"content-type", b"application/json")]
    for k, v in (headers or {}).items():
        hdrs.append((k.lower().encode(), v.encode()))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": method, "path": path, "raw_path": path.encode(), "query_string": b"",
        "headers": hdrs, "client": ("203.0.113.9", 5000), "server": ("test", 80), "scheme": "http",
        "root_path": "",
    }
    sent = {"done": False}
    out: dict = {"status": None, "body": b""}

    async def receive():
        if sent["done"]:
            return {"type": "http.disconnect"}
        sent["done"] = True
        return {"type": "http.request", "body": raw, "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
        elif message["type"] == "http.response.body":
            out["body"] += message.get("body", b"")

    asyncio.run(app(scope, receive, send))
    try:
        data = json.loads(out["body"]) if out["body"] else None
    except ValueError:
        data = None
    return out["status"], data


class TestAccessCode(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("CALMOUT_ACCESS_CODE", None)

    def test_open_when_no_code_set(self) -> None:
        os.environ.pop("CALMOUT_ACCESS_CODE", None)
        status, _ = call("GET", "/api/bootstrap")
        self.assertEqual(status, 200)

    def test_code_required_when_set(self) -> None:
        os.environ["CALMOUT_ACCESS_CODE"] = "kopi-o-123"
        status, data = call("GET", "/api/bootstrap")
        self.assertEqual(status, 401)
        self.assertEqual(data["code"], "access_code")
        status, _ = call("GET", "/api/bootstrap", headers={"X-Access-Code": "wrong"})
        self.assertEqual(status, 401)
        status, data = call("GET", "/api/bootstrap", headers={"X-Access-Code": "kopi-o-123"})
        self.assertEqual(status, 200)
        self.assertTrue(data["access_code_required"])

    def test_health_and_page_stay_open(self) -> None:
        os.environ["CALMOUT_ACCESS_CODE"] = "kopi-o-123"
        status, data = call("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(data["access_code_required"])
        status, _ = call("GET", "/")
        self.assertEqual(status, 200)


class TestRateLimitAndBudget(unittest.TestCase):
    def test_rate_limiter_window(self) -> None:
        rl = guards.RateLimiter(per_minute=2)
        self.assertTrue(rl.allow("a", now=0))
        self.assertTrue(rl.allow("a", now=1))
        self.assertFalse(rl.allow("a", now=2))
        self.assertTrue(rl.allow("b", now=2))  # other people unaffected
        self.assertTrue(rl.allow("a", now=61))  # window has passed

    def test_ai_endpoint_returns_429_when_limited(self) -> None:
        with mock.patch.object(guards.AI_RATE_LIMITER, "allow", return_value=False), \
             mock.patch("src.app.AI_RATE_LIMITER", guards.AI_RATE_LIMITER):
            status, data = call("POST", "/api/scout", {"venue_name": "Jewel Changi"})
        self.assertEqual(status, 429)
        self.assertEqual(data["code"], "rate_limited")

    def test_non_ai_endpoint_not_rate_limited(self) -> None:
        with mock.patch.object(guards.AI_RATE_LIMITER, "allow", return_value=False):
            status, _ = call("POST", "/api/quiet-spot", {"venue_id": "gardens_by_the_bay"})
        self.assertEqual(status, 200)

    def test_forwarded_ip_uses_first_address(self) -> None:
        self.assertEqual(guards.client_ip({"x-forwarded-for": "1.2.3.4, 10.0.0.1"}, "9.9.9.9"), "1.2.3.4")
        self.assertEqual(guards.client_ip({}, "9.9.9.9"), "9.9.9.9")

    def test_daily_budget_resets_each_day(self) -> None:
        b = guards.DailyBudget(limit=2)
        self.assertTrue(b.try_spend("2026-12-10"))
        self.assertTrue(b.try_spend("2026-12-10"))
        self.assertFalse(b.try_spend("2026-12-10"))
        self.assertTrue(b.try_spend("2026-12-11"))

    def test_budget_used_up_falls_back_to_offline(self) -> None:
        os.environ["GEMINI_API_KEY"] = "test-key-not-real"
        try:
            with mock.patch.object(gemini_service.DAILY_AI_BUDGET, "try_spend", return_value=False), \
                 mock.patch.object(gemini_service, "_call_gemini_json") as live:
                data = load_dataset()
                venue = get_venue_by_id(data, "gardens_by_the_bay")
                profile = data["demo_profiles"]["ethan"]
                scored = score_venue(venue=venue, profile=profile, time_window="morning",
                                     senses_catalog=data["senses"])
                result = gemini_service.generate_route_guide(venue, profile, scored, "morning")
            live.assert_not_called()
            self.assertEqual(result["engine_mode"], "local_preview")
        finally:
            os.environ.pop("GEMINI_API_KEY", None)


class TestPhotoLimits(unittest.TestCase):
    def _review(self, **extra) -> tuple[int, dict]:
        body = {"venue_id": "gardens_by_the_bay", "fact_id": "x", "sense_label": "Noise"}
        body.update(extra)
        return call("POST", "/api/review/summarize", body)

    def test_rejects_other_file_types(self) -> None:
        status, _ = self._review(image_base64="AAAA", image_mime_type="application/pdf")
        self.assertEqual(status, 422)

    def test_rejects_huge_photo(self) -> None:
        status, _ = self._review(image_base64="A" * (guards.MAX_IMAGE_BASE64_CHARS + 1),
                                 image_mime_type="image/jpeg")
        self.assertEqual(status, 422)

    def test_accepts_small_jpeg(self) -> None:
        os.environ.pop("GEMINI_API_KEY", None)
        status, _ = self._review(image_base64="AAAA", image_mime_type="image/jpeg")
        self.assertEqual(status, 200)


class TestEventsAndFeedback(unittest.TestCase):
    def test_known_event_accepted(self) -> None:
        status, _ = call("POST", "/api/event", {"name": "guide_opened"})
        self.assertEqual(status, 204)

    def test_unknown_event_rejected(self) -> None:
        status, _ = call("POST", "/api/event", {"name": "email=someone"})
        self.assertEqual(status, 400)

    def test_event_with_place_and_time(self) -> None:
        status, _ = call("POST", "/api/event", {"name": "guide_opened",
                                                "venue_id": "gardens_by_the_bay", "time_window": "evening"})
        self.assertEqual(status, 204)

    def test_event_rejects_unknown_venue_or_free_text(self) -> None:
        status, _ = call("POST", "/api/event", {"name": "guide_opened", "venue_id": "my-house"})
        self.assertEqual(status, 400)
        status, _ = call("POST", "/api/event", {"name": "guide_opened", "time_window": "3pm with Siti"})
        self.assertEqual(status, 422)

    def test_would_use_needs_a_fixed_answer(self) -> None:
        self.assertEqual(call("POST", "/api/event", {"name": "would_use", "answer": "maybe"})[0], 204)
        self.assertEqual(call("POST", "/api/event", {"name": "would_use"})[0], 400)
        self.assertEqual(call("POST", "/api/event", {"name": "would_use", "answer": "love it"})[0], 422)
        self.assertEqual(call("POST", "/api/event", {"name": "guide_opened", "answer": "yes"})[0], 400)

    def test_feedback_url_only_https(self) -> None:
        try:
            os.environ["CALMOUT_FEEDBACK_URL"] = "https://forms.example.org/calmout"
            _, data = call("GET", "/api/bootstrap")
            self.assertEqual(data["feedback_url"], "https://forms.example.org/calmout")
            os.environ["CALMOUT_FEEDBACK_URL"] = "javascript:alert(1)"
            _, data = call("GET", "/api/bootstrap")
            self.assertEqual(data["feedback_url"], "")
        finally:
            os.environ.pop("CALMOUT_FEEDBACK_URL", None)


class TestAiPrivacy(unittest.TestCase):
    """The AI sees a placeholder, not the name, and no diagnosis; the plan shows the real name."""

    def test_name_and_conditions_not_sent(self) -> None:
        data = load_dataset()
        venue = get_venue_by_id(data, "gardens_by_the_bay")
        profile = dict(data["demo_profiles"]["ethan"], name="Siti")
        scored = score_venue(venue=venue, profile=profile, time_window="morning",
                             senses_catalog=data["senses"])
        seen: dict = {}

        def fake_gemini(system_instruction, user_payload, use_google_search=False):
            seen["payload"] = user_payload
            return ({"headline": "A calm morning for [NAME]", "steps": []}, "fake-model", [])

        os.environ["GEMINI_API_KEY"] = "test-key-not-real"
        try:
            with mock.patch.object(gemini_service, "_call_gemini_json", side_effect=fake_gemini), \
                 mock.patch.object(gemini_service.DAILY_AI_BUDGET, "try_spend", return_value=True):
                result = gemini_service.generate_route_guide(venue, profile, scored, "morning")
        finally:
            os.environ.pop("GEMINI_API_KEY", None)

        payload = json.loads(seen["payload"])
        self.assertNotIn("Siti", seen["payload"])
        self.assertEqual(payload["profile"]["name"], gemini_service.NAME_PLACEHOLDER)
        self.assertNotIn("conditions", payload["profile"])
        for word in ("autism", "Autism", "ADHD"):
            self.assertNotIn(word, json.dumps(payload["profile"]))
        self.assertIn("Siti", json.dumps(result["roadmap"]))
        self.assertNotIn("[NAME]", json.dumps(result["roadmap"]))

    def test_onboarding_does_not_send_conditions(self) -> None:
        seen: dict = {}

        def fake_gemini(system_instruction, user_payload, use_google_search=False):
            seen["payload"] = user_payload
            return ({"name": "", "support_level": "moderate", "sensitivities": {}}, "fake-model", [])

        os.environ["GEMINI_API_KEY"] = "test-key-not-real"
        try:
            with mock.patch.object(gemini_service, "_call_gemini_json", side_effect=fake_gemini), \
                 mock.patch.object(gemini_service.DAILY_AI_BUDGET, "try_spend", return_value=True):
                out = gemini_service.draft_profile_from_text("Loud sounds upset him", "caregiver", ["adhd"])
        finally:
            os.environ.pop("GEMINI_API_KEY", None)
        self.assertNotIn("ADHD", seen["payload"])
        self.assertNotIn("Conditions", seen["payload"])
        self.assertEqual(out["draft"]["conditions"], ["adhd"])


if __name__ == "__main__":
    unittest.main()
