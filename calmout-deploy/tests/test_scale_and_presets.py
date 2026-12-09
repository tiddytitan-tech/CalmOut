"""1-5 sensitivity scale: old-profile conversion and condition preset rules."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.scoring import (  # noqa: E402
    PRESET_MAX,
    apply_user_overrides,
    build_condition_preset,
    build_preset_draft,
    cap_draft_sensitivities,
    convert_legacy_sensitivities,
    is_legacy_scale_profile,
    load_dataset,
    validate_preferences,
)


class TestProfileConversion(unittest.TestCase):
    def test_old_values_convert_1_to_1_2_to_3_3_to_5(self) -> None:
        old = {"sudden_noise": 1, "crowds": 2, "loud_music": 3}
        self.assertEqual(
            convert_legacy_sensitivities(old),
            {"sudden_noise": 1, "crowds": 3, "loud_music": 5},
        )

    def test_profile_without_scale_version_is_converted_once(self) -> None:
        old_profile = {"sensitivities": {"crowds": 2, "loud_music": 3, "transitions": 1}}
        self.assertTrue(is_legacy_scale_profile(old_profile))
        prefs = validate_preferences(old_profile)
        self.assertEqual(prefs["sensitivities"], {"crowds": 3, "loud_music": 5, "transitions": 1})
        self.assertEqual(prefs["scale_version"], 2)

        # Feeding the converted result back in must not convert it a second time
        again = validate_preferences({"sensitivities": prefs["sensitivities"], "scale_version": 2})
        self.assertEqual(again["sensitivities"], prefs["sensitivities"])

    def test_new_scale_profile_is_left_alone(self) -> None:
        new_profile = {"sensitivities": {"crowds": 2, "loud_music": 4}, "scale_version": 2}
        self.assertFalse(is_legacy_scale_profile(new_profile))
        self.assertEqual(
            validate_preferences(new_profile)["sensitivities"], {"crowds": 2, "loud_music": 4}
        )

    def test_unmarked_profile_with_values_above_3_is_not_reconverted(self) -> None:
        unmarked_new = {"sensitivities": {"crowds": 4, "loud_music": 2}}
        self.assertFalse(is_legacy_scale_profile(unmarked_new))
        self.assertEqual(
            validate_preferences(unmarked_new)["sensitivities"], {"crowds": 4, "loud_music": 2}
        )

    def test_demo_profiles_are_stored_on_new_scale(self) -> None:
        for pid, profile in load_dataset()["demo_profiles"].items():
            self.assertEqual(profile.get("scale_version"), 2, pid)
            for sense, val in profile["sensitivities"].items():
                self.assertIn(val, (1, 2, 3, 4, 5), f"{pid}.{sense}")

    def test_scale_has_five_labelled_steps(self) -> None:
        scale = load_dataset()["sensitivity_scale"]
        self.assertEqual([s["value"] for s in scale], [1, 2, 3, 4, 5])
        self.assertEqual(
            [s["label"] for s in scale],
            [
                "Doesn't bother them",
                "Slightly",
                "Sometimes too much",
                "Often too much",
                "Always too much",
            ],
        )
        self.assertEqual([s["emoji"] for s in scale], ["😄", "🙂", "😐", "😟", "😣"])


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestConditionPresets(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        data = load_dataset()
        cls.catalog = data["supported_conditions"]
        cls.sense_ids = [s["id"] for s in data["senses"]]

    def test_presets_in_data_stay_between_2_and_4(self) -> None:
        for cond in self.catalog:
            if not cond.get("enabled"):
                continue
            self.assertEqual(set(cond["preset"]), set(self.sense_ids), cond["id"])
            for sid, val in cond["preset"].items():
                self.assertGreaterEqual(val, 2, f"{cond['id']}.{sid}")
                self.assertLessEqual(val, 4, f"{cond['id']}.{sid}")

    def test_preset_is_capped_at_4_and_floored_at_2(self) -> None:
        fake = [{"id": "autism", "preset": {"loud_music": 5, "crowds": 1}}]
        preset = build_condition_preset(["autism"], fake, ["loud_music", "crowds", "transitions"])
        self.assertEqual(preset, {"loud_music": 4, "crowds": 2, "transitions": 2})
        self.assertNotIn(5, build_condition_preset(["autism", "adhd"], self.catalog, self.sense_ids).values())

    def test_several_conditions_take_highest_value_per_sense(self) -> None:
        fake = [
            {"id": "autism", "preset": {"crowds": 4, "background_noise": 2}},
            {"id": "adhd", "preset": {"crowds": 3, "background_noise": 4}},
        ]
        preset = build_condition_preset(["autism", "adhd"], fake, ["crowds", "background_noise"])
        self.assertEqual(preset, {"crowds": 4, "background_noise": 4})

        real = build_condition_preset(["autism", "adhd"], self.catalog, self.sense_ids)
        autism = build_condition_preset(["autism"], self.catalog, self.sense_ids)
        adhd = build_condition_preset(["adhd"], self.catalog, self.sense_ids)
        for sid in self.sense_ids:
            self.assertEqual(real[sid], max(autism[sid], adhd[sid]), sid)

    def test_user_override_always_wins(self) -> None:
        preset = build_condition_preset(["autism", "adhd"], self.catalog, self.sense_ids)
        merged = apply_user_overrides(preset, {"loud_music": 5, "crowds": 1, "transitions": 2})
        self.assertEqual(merged["loud_music"], 5)  # only the user can set 5
        self.assertEqual(merged["crowds"], 1)  # user can go below the preset
        self.assertEqual(merged["transitions"], 2)
        self.assertEqual(merged["background_noise"], preset["background_noise"])

    def test_draft_marks_sources_and_stays_a_draft(self) -> None:
        draft = build_preset_draft(["autism", "adhd"], self.catalog, self.sense_ids, {"loud_music": 5})
        self.assertTrue(draft["is_draft"])
        self.assertEqual(draft["conditions_label"], "Autism + ADHD")
        self.assertEqual(draft["sensitivities"]["loud_music"], 5)
        self.assertEqual(draft["source"]["loud_music"], "you")
        self.assertEqual(draft["source"]["background_noise"], "ADHD")  # ADHD 4 > autism 3
        self.assertEqual(draft["source"]["transitions"], "Autism")  # autism 4 > ADHD 3
        self.assertEqual(draft["source"]["touch_contact"], "Autism + ADHD")  # both 3

    def test_ai_drafts_are_capped_at_4(self) -> None:
        capped = cap_draft_sensitivities({"loud_music": 5, "crowds": 3, "transitions": "5"})
        self.assertEqual(capped, {"loud_music": PRESET_MAX, "crowds": 3, "transitions": PRESET_MAX})


class TestDemoProfileWithTwoConditions(unittest.TestCase):
    def test_maya_matches_autism_adhd_preset_plus_her_overrides(self) -> None:
        data = load_dataset()
        maya = data["demo_profiles"]["maya"]
        self.assertEqual(maya["conditions"], ["autism", "adhd"])
        draft = build_preset_draft(
            maya["conditions"],
            data["supported_conditions"],
            [s["id"] for s in data["senses"]],
            maya["user_overrides"],
        )
        self.assertEqual(maya["sensitivities"], draft["sensitivities"])
        self.assertEqual(validate_preferences(maya)["conditions_label"], "Autism + ADHD")
