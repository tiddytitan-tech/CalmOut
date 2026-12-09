"""Support level shapes the Free & Easy plan, never the colours."""

from __future__ import annotations

import copy
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.gemini_service import generate_route_guide  # noqa: E402
from src.planning import apply_support_plan, zone_colours  # noqa: E402
from src.scoring import get_venue_by_id, load_dataset, score_venue, validate_preferences  # noqa: E402


class TestSupportShapesPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.pop("GEMINI_API_KEY", None)  # use the offline closed-world builder
        cls.data = load_dataset()
        cls.senses = cls.data["senses"]
        cls.gbtb = get_venue_by_id(cls.data, "gardens_by_the_bay")
        cls.alex = cls.data["demo_profiles"]["alex_self"]  # Supertree Grove amber in the morning
        cls.maya = cls.data["demo_profiles"]["maya"]  # Autism + ADHD

    def _plan(self, profile: dict, level: str, tw: str = "morning") -> dict:
        prof = copy.deepcopy(profile)
        prof["support_level"] = level
        scored = score_venue(self.gbtb, prof, tw, self.senses)
        return generate_route_guide(self.gbtb, prof, scored, tw)["roadmap"]

    def _zone_step(self, roadmap: dict, zone_id: str) -> dict | None:
        return next(
            (s for s in roadmap["steps"] if s["step_type"] == "zone" and s["zone_id"] == zone_id),
            None,
        )

    def test_zone_takes_its_worst_item_colour(self) -> None:
        scored = score_venue(self.gbtb, self.alex, "morning", self.senses)
        colours = zone_colours(scored, self.gbtb)
        self.assertEqual(colours["gbtb_supertree_grove"], "amber")
        self.assertEqual(colours["gbtb_cloud_forest"], "red")
        self.assertEqual(colours["gbtb_flower_dome"], "green")

    def test_gentle_keeps_amber_zone_with_a_tip(self) -> None:
        plan = self._plan(self.alex, "mild")
        step = self._zone_step(plan, "gbtb_supertree_grove")
        self.assertIsNotNone(step)
        self.assertFalse(step["optional"])
        self.assertIn("Manageable with support", step["support_tip"])
        self.assertEqual(plan["support_plan"]["breaks_added"], 0)

    def test_steady_marks_amber_optional_and_adds_a_break(self) -> None:
        plan = self._plan(self.alex, "moderate")
        steps = plan["steps"]
        idx = next(i for i, s in enumerate(steps) if s.get("zone_id") == "gbtb_supertree_grove" and s["step_type"] == "zone")
        self.assertTrue(steps[idx]["optional"])
        brk = steps[idx + 1]
        self.assertEqual(brk["step_type"], "break")
        quiet_ids = {q["id"] for q in self.gbtb["quiet_spots"]}
        self.assertIn(brk["escape_quiet_spot_id"], quiet_ids)  # never an invented quiet room
        self.assertGreater(plan["support_plan"]["breaks_added"], 0)

    def test_high_leaves_out_amber_and_red_and_shows_quiet_spot_every_step(self) -> None:
        plan = self._plan(self.alex, "high")
        self.assertIsNone(self._zone_step(plan, "gbtb_supertree_grove"))
        self.assertIsNone(self._zone_step(plan, "gbtb_cloud_forest"))
        skipped = {s["zone_id"] for s in plan["support_plan"]["skipped_for_comfort"]}
        self.assertEqual(skipped, {"gbtb_supertree_grove", "gbtb_cloud_forest"})
        self.assertTrue(plan["steps"])
        for step in plan["steps"]:
            self.assertTrue(step["show_quiet_spot"])
            self.assertIsNotNone(step["escape_quiet_spot"])

    def test_high_does_not_give_tips_for_a_left_out_favourite(self) -> None:
        plan = self._plan(self.maya, "high")  # loves dinosaurs; Cloud Forest is red
        self.assertIsNone(self._zone_step(plan, "gbtb_cloud_forest"))
        self.assertIn("left out today", plan["conflict_resolution"])

    def test_high_keeps_everything_optional_when_every_zone_is_hard(self) -> None:
        venue = copy.deepcopy(self.gbtb)
        prefs = validate_preferences({**self.maya, "support_level": "high"})
        roadmap = {
            "steps": [
                {"zone_id": z["id"], "zone_name": z["name"], "cited_fact_ids": []}
                for z in venue["zones"]
            ]
        }
        scored = {
            "items": [
                {"zone_id": z["id"], "impact": {"color": "red"}} for z in venue["zones"]
            ]
        }
        shaped = apply_support_plan(roadmap, venue, scored, prefs)
        self.assertEqual(len(shaped["steps"]), len(venue["zones"]))
        self.assertTrue(all(s["optional"] for s in shaped["steps"]))
        self.assertEqual(shaped["support_plan"]["skipped_for_comfort"], [])

    def test_red_zone_is_optional_at_every_level(self) -> None:
        for level in ("mild", "moderate"):
            plan = self._plan(self.maya, level)
            step = self._zone_step(plan, "gbtb_cloud_forest")
            self.assertTrue(step["optional"], level)

    def test_colours_are_identical_across_support_levels(self) -> None:
        results = []
        for level in ("mild", "moderate", "high"):
            prof = {**self.maya, "support_level": level}
            scored = score_venue(self.gbtb, prof, "evening", self.senses)
            results.append({i["fact_id"]: i["impact"]["color"] for i in scored["items"]})
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1], results[2])

    def test_steps_are_renumbered_in_order(self) -> None:
        plan = self._plan(self.maya, "moderate")
        self.assertEqual([s["step_number"] for s in plan["steps"]], list(range(1, len(plan["steps"]) + 1)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
