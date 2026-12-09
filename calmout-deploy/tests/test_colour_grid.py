"""One test per cell of CalmOut's colour grid (README: "How CalmOut decides colours").

The expected table is written out here independently of src/scoring.py, so a
change to the grid in code must be matched by a deliberate change here.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.scoring import compare_sensory_variable  # noqa: E402

# Rows: sensitivity 1-5. Columns: location intensity 0, 1, 2, 3.
EXPECTED = {
    1: ("green", "green", "green", "green"),
    2: ("green", "green", "green", "amber"),
    3: ("green", "green", "amber", "red"),
    4: ("green", "amber", "red", "red"),
    5: ("green", "amber", "red", "red"),
}


def _fact(intensity: int) -> dict:
    return {
        "fact_id": "grid_test",
        "sense_id": "loud_music",
        "present": "no" if intensity == 0 else "yes",
        "location_intensity": intensity,
        "tier": "verified",
    }


class TestColourGrid(unittest.TestCase):
    def _check(self, sens: int, intensity: int) -> None:
        result = compare_sensory_variable(_fact(intensity), user_sensitivity=sens)
        self.assertEqual(result["color"], EXPECTED[sens][intensity])
        self.assertEqual(result["grid_cell"], f"{sens}x{intensity}")

    def test_unknown_intensity_is_always_grey(self) -> None:
        unknown_shapes = [
            {"present": "unknown", "location_intensity": None, "tier": "unknown"},
            {"present": "yes", "location_intensity": None, "tier": "ai_estimate"},
            {"present": "yes", "location_intensity": 3, "tier": "unknown"},
        ]
        for shape in unknown_shapes:
            fact = {"fact_id": "grid_unknown", "sense_id": "loud_music", **shape}
            for sens in range(1, 6):
                for level in ("mild", "moderate", "high"):
                    res = compare_sensory_variable(fact, user_sensitivity=sens, support_level=level)
                    self.assertEqual(res["color"], "grey")
                    self.assertIsNone(res["grid_cell"])
                    self.assertIsNone(res["location_intensity"])


def _make_cell_test(sens: int, intensity: int):
    def test(self: TestColourGrid) -> None:
        self._check(sens, intensity)

    test.__doc__ = f"Sensitivity {sens} x intensity {intensity} -> {EXPECTED[sens][intensity]}"
    return test


for _sens in range(1, 6):
    for _intensity in range(0, 4):
        setattr(
            TestColourGrid,
            f"test_cell_sensitivity_{_sens}_intensity_{_intensity}",
            _make_cell_test(_sens, _intensity),
        )

if __name__ == "__main__":
    unittest.main(verbosity=2)
