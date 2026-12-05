"""Automated Verification Suite ('How We Checked It') for CalmOut.

Verifies:
  1. Demo scope: exactly 2 venues (Gardens by the Bay & Northpoint City).
  2. Preferences validation: only 'autism' is selectable; invalid conditions rejected.
  3. 1-3 sensitivity scale x location sensory intensity (0-3) x Autism support level
     ('mild', 'moderate', 'high') accurately distinguishes potential issues vs not a problem.
  4. Gardens by the Bay Morning (green) -> Evening (red) flip is 100% deterministic.
  5. Unknown sensory variables are NEVER guessed even at high support & sensitivity 3.
  6. 'Too much' quiet-spot lookup resolves exact zone quiet spots without inventing rooms.
  7. Verification Gate & Facility Firewall catch and block hallucinated IDs / fake quiet rooms.
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.gemini_service import generate_route_guide, summarize_community_review  # noqa: E402
from src.scoring import (  # noqa: E402
    compare_sensory_variable,
    get_nearest_quiet_spot,
    get_venue_by_id,
    load_dataset,
    score_venue,
    validate_preferences,
)
from src.verification import verify_roadmap, verify_scout_result  # noqa: E402


class TestCalmOutPreferencesAndGrounding(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = load_dataset()
        cls.senses = cls.dataset["senses"]
        cls.ethan = cls.dataset["demo_profiles"]["ethan"]
        cls.alex = cls.dataset["demo_profiles"]["alex_self"]
        cls.gbtb = get_venue_by_id(cls.dataset, "gardens_by_the_bay")
        cls.northpoint = get_venue_by_id(cls.dataset, "northpoint_city")

    def test_demo_contains_only_gbtb_and_one_mall(self) -> None:
        venue_ids = [v["id"] for v in self.dataset["venues"]]
        self.assertEqual(venue_ids, ["gardens_by_the_bay", "northpoint_city"])

    def test_only_autism_condition_is_allowed_in_demo(self) -> None:
        valid = validate_preferences(self.ethan)
        self.assertEqual(valid["condition"], "autism")
        self.assertEqual(valid["support_level"], "moderate")

        bad_profile = copy.deepcopy(self.ethan)
        bad_profile["condition"] = "adhd"
        with self.assertRaises(ValueError):
            validate_preferences(bad_profile)

    def test_one_to_three_scale_compared_against_location_intensity(self) -> None:
        intense_music = {
            "fact_id": "test_music",
            "sense_id": "loud_music",
            "present": "yes",
            "location_intensity": 3,
            "tier": "verified",
        }
        # User rates loud_music = 1 (No issue) -> NOT a problem even when location is 3/3
        not_a_problem = compare_sensory_variable(
            intense_music, user_sensitivity=1, support_level="high", condition="autism"
        )
        self.assertEqual(not_a_problem["color"], "green")
        self.assertFalse(not_a_problem["is_potential_issue"])

        # User rates loud_music = 3 (High) -> potential issue
        high_issue = compare_sensory_variable(
            intense_music, user_sensitivity=3, support_level="moderate", condition="autism"
        )
        self.assertEqual(high_issue["color"], "red")
        self.assertTrue(high_issue["is_potential_issue"])

    def test_support_level_mild_to_high_shifts_borderline_sensory_variables(self) -> None:
        moderate_waterfall = {
            "fact_id": "test_waterfall",
            "sense_id": "background_noise",
            "present": "yes",
            "location_intensity": 2,
            "tier": "reported",
        }
        mild_eval = compare_sensory_variable(
            moderate_waterfall, user_sensitivity=2, support_level="mild", condition="autism"
        )
        moderate_eval = compare_sensory_variable(
            moderate_waterfall, user_sensitivity=2, support_level="moderate", condition="autism"
        )
        high_eval = compare_sensory_variable(
            moderate_waterfall, user_sensitivity=2, support_level="high", condition="autism"
        )

        # Mild support handles moderate (2/3) background noise; Steady & High flag it
        self.assertEqual(mild_eval["color"], "green")
        self.assertFalse(mild_eval["is_potential_issue"])
        self.assertEqual(moderate_eval["color"], "red")
        self.assertTrue(moderate_eval["is_potential_issue"])
        self.assertGreater(high_eval["risk_score"], moderate_eval["risk_score"])

        # Mild mall AC (intensity 1) with sensitivity 2: green at moderate, red at high
        mild_ac = {
            "fact_id": "test_ac",
            "sense_id": "cold_aircon",
            "present": "yes",
            "location_intensity": 1,
            "tier": "ai_estimate",
        }
        ac_mod = compare_sensory_variable(
            mild_ac, user_sensitivity=2, support_level="moderate", condition="autism"
        )
        ac_high = compare_sensory_variable(
            mild_ac, user_sensitivity=2, support_level="high", condition="autism"
        )
        self.assertEqual(ac_mod["color"], "green")
        self.assertEqual(ac_high["color"], "red")

    def test_unknown_is_never_guessed_even_at_high_support(self) -> None:
        unknown_fact = {
            "fact_id": "test_unknown",
            "sense_id": "sudden_noise",
            "present": "unknown",
            "location_intensity": None,
            "tier": "unknown",
        }
        res = compare_sensory_variable(
            unknown_fact, user_sensitivity=3, support_level="high", condition="autism"
        )
        self.assertEqual(res["color"], "grey")
        self.assertIsNone(res["is_potential_issue"])
        self.assertEqual(res["impact_label"], "Not confirmed")

    def test_gardens_by_the_bay_morning_to_evening_flip_is_deterministic(self) -> None:
        morning_1 = score_venue(self.gbtb, self.ethan, "morning", self.senses)
        morning_2 = score_venue(self.gbtb, self.ethan, "morning", self.senses)
        evening_1 = score_venue(self.gbtb, self.ethan, "evening", self.senses)
        evening_2 = score_venue(self.gbtb, self.ethan, "evening", self.senses)

        self.assertEqual(morning_1, morning_2)
        self.assertEqual(evening_1, evening_2)
        self.assertEqual(morning_1["overall"]["color"], "green")
        self.assertEqual(evening_1["overall"]["color"], "red")

        m_music = next(i for i in morning_1["items"] if i["sense_id"] == "loud_music")
        e_music = next(i for i in evening_1["items"] if i["sense_id"] == "loud_music")
        self.assertEqual(m_music["impact"]["color"], "green")
        self.assertEqual(e_music["impact"]["color"], "red")

    def test_northpoint_city_honest_gaps_and_verified_library_quiet_spot(self) -> None:
        scored = score_venue(self.northpoint, self.ethan, "evening", self.senses)
        self.assertGreaterEqual(scored["counts"]["unknown"], 5)
        self.assertEqual(scored["overall"]["color"], "grey")

        quiet = get_nearest_quiet_spot(self.northpoint, "np_main_mall")
        self.assertTrue(quiet["found"])
        self.assertIn("Yishun Public Library", quiet["quiet_spot"]["name"])

    def test_too_much_never_invents_quiet_room_when_missing(self) -> None:
        empty_venue = copy.deepcopy(self.northpoint)
        empty_venue["quiet_spots"] = []
        res = get_nearest_quiet_spot(empty_venue, "np_main_mall")
        self.assertFalse(res["found"])
        self.assertIsNone(res["quiet_spot"])

    def test_verification_gate_blocks_hallucinated_fact_ids_and_fake_quiet_rooms(self) -> None:
        adversarial = {
            "headline": "Adversarial test plan",
            "conflict_resolution": None,
            "prep_checklist": ["Ear defenders"],
            "steps": [
                {
                    "step_number": 1,
                    "zone_id": "gbtb_cloud_forest",
                    "zone_name": "Cloud Forest",
                    "timing_hint": "Start early",
                    "is_optional": False,
                    "why_this_order": "Test",
                    "what_to_expect": "Misting every 2 hours.",
                    "transition_warning": "Put on ear defenders.",
                    "escape_option": "Go to the secret underground sensory pod.",
                    "escape_quiet_spot_id": "fake_underground_sensory_pod_999",
                    "cited_fact_ids": [
                        "gbtb_cloud_forest_misting_noise",
                        "hallucinated_fact_id_404",
                    ],
                }
            ],
            "honest_gaps": [],
        }
        verified = verify_roadmap(adversarial, self.gbtb)
        audit = verified["audit"]
        step = verified["roadmap"]["steps"][0]

        self.assertFalse(audit["passed"])
        self.assertIn("hallucinated_fact_id_404", audit["blocked_fact_ids"])
        self.assertIn("fake_underground_sensory_pod_999", audit["blocked_quiet_spot_ids"])
        self.assertEqual(step["cited_fact_ids"], ["gbtb_cloud_forest_misting_noise"])
        self.assertEqual(step["escape_quiet_spot_id"], "gbtb_quiet_heritage")

    def test_open_world_scout_firewall_blocks_unverified_facilities(self) -> None:
        raw_scout = {
            "venue_name": "Sample Mall SG",
            "area": "Central",
            "hours": "10am-10pm",
            "summary": "Busy mall",
            "quiet_spots": [
                {
                    "name": "Invented Sensory Room L3",
                    "exact_location": "Level 3",
                    "hours": "10am-10pm",
                    "source_hint": "randomblog.example.com",
                }
            ],
            "facts": [
                {
                    "sense_id": "sudden_noise",
                    "present": "no",
                    "short_label": "No hand dryers",
                    "detail": "Guessed no loud dryers",
                    "suggested_tier": "ai_estimate",
                    "reason": "Guessing",
                },
                {
                    "sense_id": "crowds",
                    "present": "yes",
                    "short_label": "Evening mall crowds",
                    "detail": "Busy at dinner time",
                    "suggested_tier": "ai_estimate",
                    "reason": "Suburban mall dinner peak",
                },
            ],
        }
        res = verify_scout_result(
            raw_scout,
            [{"title": "randomblog.example.com", "url": "https://randomblog.example.com/post"}],
        )
        self.assertEqual(res["quiet_spots"], [])
        self.assertIn("Invented Sensory Room L3", res["audit"]["blocked_unverified_facilities"])
        noise = next(f for f in res["facts"] if f["sense_id"] == "sudden_noise")
        self.assertEqual(noise["tier"], "unknown")

    def test_roadmap_pipeline_end_to_end_passes_verification_gate(self) -> None:
        profile_with_mem = copy.deepcopy(self.ethan)
        profile_with_mem["trip_memory"] = [
            {"venue": "Gardens by the Bay", "mood": "calm", "tags": ["Ear defenders helped"]}
        ]
        scored = score_venue(self.gbtb, profile_with_mem, "morning", self.senses)
        res = generate_route_guide(self.gbtb, profile_with_mem, scored, "morning")
        self.assertTrue(res["audit"]["passed"])
        self.assertGreaterEqual(res["audit"]["verified_source_count"], 3)
        self.assertIn("Ear defenders helped", res["memory_applied"])

    def test_community_review_upgrades_unknown_only_and_never_overwrites_verified(self) -> None:
        review = summarize_community_review(
            venue_name="Northpoint City",
            sense_label="Bright LED signs & glare",
            user_note="Bright promo screens near basement escalator, much calmer near Level 4 library.",
            present="yes",
            location_intensity=3,
            image_base64="data:image/jpeg;base64,/9j/4AAQ",
            image_mime_type="image/jpeg",
        )
        self.assertTrue(len(review["bullet_points"]) >= 1)
        self.assertIsNotNone(review["photo_summary"])

        # Upgrades unknown Northpoint item -> reported and scores red for Ethan
        reports = {
            "np_lights_unknown": review,
            "gbtb_rhapsody_evening_music": {
                "present": "no",
                "location_intensity": 0,
                "short_summary": "Attempt to overwrite verified fact",
            },
        }
        np_scored = score_venue(self.northpoint, self.ethan, "evening", self.senses, reports)
        lights = next(i for i in np_scored["items"] if i["fact_id"] == "np_lights_unknown")
        self.assertEqual(lights["tier"], "reported")
        self.assertEqual(lights["impact"]["color"], "red")

        # Verified Gardens by the Bay fact MUST NOT be overwritten,
        # while attaching the community note cleanly alongside official verified data
        gbtb_scored = score_venue(self.gbtb, self.ethan, "evening", self.senses, reports)
        music = next(i for i in gbtb_scored["items"] if i["fact_id"] == "gbtb_rhapsody_evening_music")
        self.assertEqual(music["tier"], "verified")
        self.assertEqual(music["present"], "yes")
        self.assertIn("community_note", music)
        self.assertEqual(music["community_note"]["short_summary"], "Attempt to overwrite verified fact")


if __name__ == "__main__":
    unittest.main(verbosity=2)
