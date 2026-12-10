"""Design tokens: text contrast in every display theme, and status colours kept for statuses.

The app's colours live in CSS variables in src/static/styles.css. Each display
theme (Postcard, Dusk, Big & simple) only overrides token values, so checking the
tokens checks every screen's colour pairs.
"""

import re
import unittest
from pathlib import Path

CSS_PATH = Path(__file__).resolve().parents[1] / "src" / "static" / "styles.css"
CSS = CSS_PATH.read_text(encoding="utf-8")

TEXT_MIN = 4.5  # WCAG AA for normal text
UI_MIN = 3.0  # WCAG AA for borders of controls and other UI parts

# (text token, background token): every pair the components use for text
TEXT_PAIRS = [
    ("--c-text", "--c-bg"),
    ("--c-text", "--c-surface"),
    ("--c-text", "--c-surface-2"),
    ("--c-text-soft", "--c-bg"),
    ("--c-text-soft", "--c-surface"),
    ("--c-text-soft", "--c-surface-2"),
    ("--c-heading", "--c-bg"),
    ("--c-heading", "--c-surface"),
    ("--c-link", "--c-bg"),
    ("--c-link", "--c-surface"),
    ("--c-on-brand", "--c-brand"),
    ("--c-on-accent", "--c-accent"),
    ("--c-on-accent-soft", "--c-accent-soft"),
    ("--c-on-hero", "--c-hero"),
    ("--c-on-hero-soft", "--c-hero"),
    ("--c-quiet-text", "--c-quiet-bg"),
    ("--s-good", "--s-good-bg"),
    ("--s-support", "--s-support-bg"),
    ("--s-ahead", "--s-ahead-bg"),
    ("--s-checking", "--s-checking-bg"),
    ("--s-optional", "--s-optional-bg"),
]

UI_PAIRS = [
    ("--c-border-strong", "--c-surface"),  # outlines of buttons and inputs
    ("--c-quiet-line", "--c-quiet-bg"),  # quiet-spot card border
    ("--c-accent", "--c-bg"),  # selected controls stand out from the page
]


def _block(selector: str) -> dict[str, str]:
    m = re.search(re.escape(selector) + r"\s*\{(.*?)\n\}", CSS, re.S)
    if not m:
        raise AssertionError(f"Token block {selector} not found in styles.css")
    return dict(re.findall(r"(--[\w-]+):\s*([^;]+);", m.group(1)))


BASE = _block(":root")
THEMES = {
    "postcard": BASE,
    "dusk": {**BASE, **_block(':root[data-theme="dusk"]')},
    "big": {**BASE, **_block(':root[data-theme="big"]')},
}


def _hex(value: str) -> tuple[float, float, float]:
    value = value.strip()
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", value)
    if not m:
        raise AssertionError(f"Colour token must be a 6-digit hex colour, got {value!r}")
    h = m.group(1)
    return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _luminance(rgb: tuple[float, float, float]) -> float:
    def ch(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = _luminance(_hex(a)), _luminance(_hex(b))
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


class TestDesignTokens(unittest.TestCase):
    def test_text_contrast_in_every_theme(self):
        for theme, tokens in THEMES.items():
            for fg, bg in TEXT_PAIRS:
                with self.subTest(theme=theme, pair=(fg, bg)):
                    ratio = contrast(tokens[fg], tokens[bg])
                    self.assertGreaterEqual(ratio, TEXT_MIN, f"{theme}: {fg} on {bg} is {ratio:.2f}:1")

    def test_ui_contrast_in_every_theme(self):
        for theme, tokens in THEMES.items():
            for fg, bg in UI_PAIRS:
                with self.subTest(theme=theme, pair=(fg, bg)):
                    ratio = contrast(tokens[fg], tokens[bg])
                    self.assertGreaterEqual(ratio, UI_MIN, f"{theme}: {fg} on {bg} is {ratio:.2f}:1")

    def test_status_colours_only_used_for_statuses(self):
        """--s-* tokens (green/amber/red/grey/purple) may only paint status pills and group stripes."""
        allowed = re.compile(r"\.status--|\.group-card\.group-")
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
            if "var(--s-" in body:
                with self.subTest(selector=selector.strip()):
                    self.assertRegex(selector, allowed)

    def test_body_text_is_at_least_16px_and_scales(self):
        """Body text uses rem (follows the phone's text size) and is never below 1rem."""
        self.assertIn("--fs-body: calc(1rem * var(--text-scale))", CSS)
        self.assertRegex(CSS, r"body\s*\{[^}]*font-size:\s*var\(--fs-body\)")
        self.assertNotRegex(CSS, r"font-size:\s*\d+(\.\d+)?px", "use rem tokens, not px, for text")

    def test_reduced_motion_is_respected(self):
        self.assertIn("@media (prefers-reduced-motion: reduce)", CSS)


if __name__ == "__main__":
    unittest.main()
