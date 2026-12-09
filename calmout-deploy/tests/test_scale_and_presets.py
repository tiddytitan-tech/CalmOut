"""1-5 sensitivity scale: old-profile conversion and condition preset rules."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.scoring import (  # noqa: E402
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
