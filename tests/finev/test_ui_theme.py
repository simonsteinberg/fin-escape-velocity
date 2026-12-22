"""Tests for the bundled stylesheet: tokens, contrast and scheme parity."""

from __future__ import annotations

import re

import pytest

from finev.ui_cashflow import SOURCE_COLOR_TOKENS
from finev.ui_view import SERIES_COLOR_COUNT, frame_js, theme_css

#: The petrol the app has always used for its light-mode brand surfaces.
_PETROL = "#0f766e"

_RAW_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|hsl)a?\(")


def _rules(css: str) -> str:
    """Strip comments from a stylesheet."""
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _tokens(selector: str) -> dict[str, str]:
    """Return the custom properties of the first rule for ``selector``."""
    match = re.search(
        rf"^{re.escape(selector)} \{{(.*?)^\}}",
        _rules(theme_css()),
        flags=re.DOTALL | re.MULTILINE,
    )
    assert match is not None, selector
    pairs = re.findall(r"(--[\w-]+):\s*([^;]+);", match.group(1))
    return dict(pairs)


def _scheme(name: str) -> dict[str, str]:
    """Return the resolved tokens of the ``light`` or ``dark`` scheme."""
    tokens = _tokens(":root") | _tokens("body")
    if name == "dark":
        tokens |= _tokens(".body--dark")
    return {
        key: re.sub(r"^var\((--[\w-]+)\)$", lambda m: tokens[m[1]], value)
        for key, value in tokens.items()
    }


def _channels(color: str) -> list[float]:
    """Return the linear sRGB channels of a ``#rrggbb`` color."""
    values = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return [
        v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        for v in values
    ]


def _contrast(first: str, second: str) -> float:
    """Return the WCAG contrast ratio of two ``#rrggbb`` colors."""
    low, high = sorted(
        sum(
            weight * channel
            for weight, channel in zip(
                (0.2126, 0.7152, 0.0722), _channels(color), strict=True
            )
        )
        for color in (first, second)
    )
    return (high + 0.05) / (low + 0.05)


def test_light_brand_is_the_established_petrol() -> None:
    assert _scheme("light")["--brand"] == _PETROL


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_text_and_accent_colors_are_readable(scheme: str) -> None:
    tokens = _scheme(scheme)
    surfaces = (
        "--surface-page",
        "--surface-panel",
        "--surface-chrome",
        "--surface-raised",
        "--surface-well",
    )
    for ink in ("--ink", "--ink-soft", "--ink-muted", "--brand", "--danger"):
        for surface in surfaces:
            ratio = _contrast(tokens[ink], tokens[surface])
            assert ratio >= 4.5, (ink, surface, round(ratio, 2))
    for fill in ("--brand", "--brand-hover"):
        assert _contrast(tokens["--brand-contrast"], tokens[fill]) >= 4.5


def _background_token(selector: str) -> str:
    """Return the surface token a rule paints ``selector`` with."""
    pattern = (
        rf"(?m)^{re.escape(selector)} \{{[^}}]*?"
        r"background: var\((--[\w-]+)\)"
    )
    match = re.search(pattern, _rules(theme_css()))
    assert match, selector
    return match[1]


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_asset_tiles_are_brighter_than_their_card(scheme: str) -> None:
    tokens = _scheme(scheme)
    tile = tokens[_background_token(".fev-asset")]
    card = tokens[_background_token(".q-card.fev-assets")]

    # Contrast against black grows with luminance.
    assert _contrast(tile, "#000000") > _contrast(card, "#000000")


def test_dark_scheme_redefines_every_color_role() -> None:
    light, dark = _tokens("body"), _tokens(".body--dark")
    quasar = {key for key in light if key.startswith("--q-")}
    # A role missing in one scheme would leak the other scheme's color.
    assert set(light) - quasar == set(dark)


def test_every_token_is_defined_and_used() -> None:
    css = _rules(theme_css())
    defined = set(re.findall(r"(--[\w-]+)\s*:", css))
    used = set(re.findall(r"var\((--[\w-]+)\)", css))
    script = frame_js()
    used |= set(re.findall(r'token\("(--[\w-]+)"\)', script))
    used |= set(SOURCE_COLOR_TOKENS.values())
    assert "--series-${n}" in script
    used |= {f"--series-{n}" for n in range(1, SERIES_COLOR_COUNT + 1)}

    assert used <= defined
    # Quasar reads the --q-* variables itself.
    assert {t for t in defined - used if not t.startswith("--q-")} == set()


def test_raw_colors_appear_only_in_token_blocks() -> None:
    rules = _rules(theme_css())
    without_tokens = re.sub(r"--[\w-]+:[^;]+;", "", rules)
    assert _RAW_COLOR_RE.findall(without_tokens) == []
    assert _RAW_COLOR_RE.findall(frame_js()) == []


@pytest.mark.spec("UI-05")
def test_no_external_resource_is_referenced() -> None:
    # The app handles private finance data: nothing may load from elsewhere.
    for source in (theme_css(), frame_js()):
        assert "http" not in source
        assert "@import" not in source
        assert "url(" not in source
