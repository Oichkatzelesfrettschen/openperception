"""Tests for the Brettel 1997 CIEDE2000 checks of GATE-003.

Prediction recorded before the first run against the tokens of origin/main
f37fe36: the protan variant's primary-vs-accent and danger-vs-ally pairs
(#2E2AA1 against #B12179) measure about 8.9 under Brettel 1997 protan and
fail the floor of 10; every other simulated pair passes; the default and
mono variants get no simulated checks.
"""

import itertools
import json
import re
import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from validators.base import Status
from validators.cvd import (
    SIMULATED_DE2000_THRESHOLDS,
    CVDGate,
    brettel_simulate_hex,
    ciede2000,
    simulated_de2000,
)


pytest.importorskip("numpy")

# Sharma, Wu and Dalal (2005), test pairs 1, 7, 9 to 16, 17 and 25; pairs 9
# to 16 straddle the hue discontinuity, so their mean hue takes the branch
# h1' + h2' >= 360.
SHARMA_PAIRS = (
    ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
    ((50.0, 0.0, 0.0), (50.0, -1.0, 2.0), 2.3669),
    ((50.0, 2.4900, -0.0010), (50.0, -2.4900, 0.0009), 7.1792),
    ((50.0, 2.4900, -0.0010), (50.0, -2.4900, 0.0010), 7.1792),
    ((50.0, 2.4900, -0.0010), (50.0, -2.4900, 0.0011), 7.2195),
    ((50.0, 2.4900, -0.0010), (50.0, -2.4900, 0.0012), 7.2195),
    ((50.0, -0.0010, 2.4900), (50.0, 0.0009, -2.4900), 4.8045),
    ((50.0, -0.0010, 2.4900), (50.0, 0.0010, -2.4900), 4.8045),
    ((50.0, -0.0010, 2.4900), (50.0, 0.0011, -2.4900), 4.7461),
    ((50.0, 2.5, 0.0), (50.0, 0.0, -2.5), 4.3065),
    ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
)


@pytest.mark.parametrize(("lab1", "lab2", "expected"), SHARMA_PAIRS)
def test_ciede2000_matches_sharma_reference(lab1, lab2, expected):
    assert ciede2000(lab1, lab2) == pytest.approx(expected, abs=1e-4)
    assert ciede2000(lab2, lab1) == pytest.approx(expected, abs=1e-4)


def test_thresholds_match_spec():
    # Reads each Brettel discriminability threshold from the GATE-003 block of
    # the spec, so a change to either side fails here.
    spec = (
        Path(__file__).resolve().parents[2] / "specs" / "VALIDATORS_FRAMEWORK.md"
    ).read_text(encoding="utf-8")
    block = spec[spec.index("cvd_gate:") : spec.index("non_color_redundancy")]
    found = {
        name: float(threshold)
        for name, threshold in re.findall(
            r"name: (protan|deutan|tritan)_discriminability\n(?:.*\n)*?\s+threshold: ([0-9.]+)",
            block,
        )
    }
    assert found == SIMULATED_DE2000_THRESHOLDS
    assert found == {"protan": 10.0, "deutan": 10.0, "tritan": 8.0}


# One confusion pair per deficiency: each collapses under its own simulation
# and stays apart under the other two, so a swapped or constant simulator
# fails.
CONFUSION_PAIRS = {
    "protan": ("#00A000", "#FF8000"),
    "deutan": ("#FF0000", "#00A000"),
    "tritan": ("#00C0C0", "#20C0A0"),
}


@pytest.mark.parametrize("deficiency", sorted(CONFUSION_PAIRS))
def test_brettel_collapses_each_deficiency_confusion_pair(deficiency):
    a, b = CONFUSION_PAIRS[deficiency]
    assert simulated_de2000(a, b, deficiency) < 5.0
    for other in set(CONFUSION_PAIRS) - {deficiency}:
        assert simulated_de2000(a, b, other) > 10.0
    white = brettel_simulate_hex("#FFFFFF", deficiency)
    assert all(int(white[i : i + 2], 16) >= 0xFE for i in (1, 3, 5))


def _variant_tokens(primary: str, accent: str) -> dict:
    return {
        "default": {
            "gray": {"400": "#9CA3AF", "500": "#6B7280"},
            "brand": {
                "primaryStrong": "#3730A3",
                "accentStrong": "#B91C9C",
                "link": "#3730A3",
                "border": "#D1D5DB",
                "focusRing": "#A5B4FC",
            },
            "viz": {"markers": ["circle", "triangle"], "dashes": [[0, 0], [6, 3]]},
        },
        "protan": {
            "brand": {
                "primary": "#3D35C8",
                "primaryStrong": primary,
                "accent": "#D62A8A",
                "accentStrong": accent,
                "link": primary,
            },
            "viz": {"markers": ["circle", "triangle"], "dashes": [[0, 0], [6, 3]]},
        },
    }


def _checks(tmp_path: Path, tokens: dict) -> dict:
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps(tokens))
    missing = tmp_path / "absent-semantic.json"
    result = CVDGate(path, missing).validate()
    return {check.name: check for check in result.checks}


def test_previous_protan_accent_fails_brettel_protan(tmp_path):
    checks = _checks(tmp_path, _variant_tokens("#2E2AA1", "#B12179"))
    check = checks["protan/primary-vs-accent/brettel-protan"]
    assert check.status == Status.FAIL
    assert check.value == pytest.approx(9.0, abs=0.05)
    assert checks["protan/primary-vs-accent"].status == Status.PASS


def test_adjusted_protan_primary_passes_brettel_protan(tmp_path):
    checks = _checks(tmp_path, _variant_tokens("#281F97", "#B12179"))
    check = checks["protan/primary-vs-accent/brettel-protan"]
    assert check.status == Status.PASS
    assert check.value == pytest.approx(10.7, abs=0.05)


def test_default_variant_gets_no_simulated_checks(tmp_path):
    checks = _checks(tmp_path, _variant_tokens("#281F97", "#B12179"))
    assert not [
        name for name in checks if name.startswith("default/") and "/brettel-" in name
    ]


def test_repo_tokens_pass_every_simulated_check():
    result = CVDGate().validate()
    simulated = [c for c in result.checks if "/brettel-" in c.name]
    assert len(simulated) == 18
    failed = {c.name: round(c.value, 2) for c in simulated if c.status != Status.PASS}
    assert failed == {}


def _lowest_categorical(series: list[str], deficiency: str) -> float:
    return min(
        simulated_de2000(a, b, deficiency) for a, b in itertools.combinations(series, 2)
    )


def test_known_issue_measurements_reproduce():
    # The values docs/KNOWN_ISSUES.md quotes for KI-010 and KI-012.
    assert simulated_de2000("#3730A3", "#B91C9C", "protan") == pytest.approx(
        7.2, abs=0.05
    )
    root = Path(__file__).resolve().parents[2] / "tokens"
    tokens = json.loads((root / "color-tokens.json").read_text(encoding="utf-8"))
    variants = tokens.get("variants", tokens)
    own = {
        d: round(_lowest_categorical(variants[d]["viz"]["categorical"], d), 1)
        for d in ("protan", "deutan", "tritan")
    }
    assert own == {"protan": 12.5, "deutan": 13.3, "tritan": 8.5}
    default = variants["default"]["viz"]["categorical"]
    assert round(_lowest_categorical(default, "deutan"), 1) == 3.0
    expected = {
        "experimental-red-mahogany.json": {"protan": 6.5, "deutan": 4.5, "tritan": 6.5},
        "experimental-mauve-burgundy.json": {
            "protan": 9.5,
            "deutan": 10.5,
            "tritan": 9.0,
        },
    }
    for name, values in expected.items():
        palette = json.loads((root / name).read_text(encoding="utf-8"))
        palette = palette.get("variants", palette)
        got = {
            d: round(_lowest_categorical(palette[d]["viz"]["categorical"], d), 1)
            for d in values
        }
        assert got == values, name


def _default_brand() -> dict:
    root = Path(__file__).resolve().parents[2] / "tokens"
    tokens = json.loads((root / "color-tokens.json").read_text(encoding="utf-8"))
    return tokens.get("variants", tokens)["default"]["brand"]


def test_default_strong_pair_clears_the_protan_floor():
    # KI-010: primaryStrong moved from #3730A3 (7.2) to #391DA7.
    brand = _default_brand()
    de = simulated_de2000(brand["primaryStrong"], brand["accentStrong"], "protan")
    assert de >= SIMULATED_DE2000_THRESHOLDS["protan"]
    assert de == pytest.approx(10.56, abs=0.05)
    assert brand["link"] == brand["primaryStrong"]


def test_default_pairs_still_under_the_floors_match_ki010():
    brand = _default_brand()
    got = {
        (a, b, d): round(simulated_de2000(brand[a], brand[b], d), 1)
        for a, b, d in (
            ("primary", "accent", "protan"),
            ("primary", "accent", "deutan"),
            ("primary", "accentStrong", "protan"),
            ("accent", "accentStrong", "protan"),
            ("accent", "accentStrong", "tritan"),
        )
    }
    assert list(got.values()) == [2.8, 8.8, 9.9, 7.7, 6.6]


def _float_de2000(hex1: str, hex2: str, deficiency: str) -> float:
    """CIEDE2000 between Brettel 1997 simulations kept in float, never rounded
    to 8 bits, through the same simulator, CIELAB conversion and formula."""
    import numpy as np
    from validators import cvd

    simulate, simulator = cvd._brettel_simulator()

    def lab(hex_color: str) -> tuple[float, float, float]:
        srgb = np.array([int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)])
        linear = np.where(
            srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4
        )
        out = simulator._simulate_cvd_linear_rgb(
            linear.reshape(1, 1, 3), simulate.Deficiency[deficiency.upper()], 1.0
        )
        out = np.clip(out.reshape(3), 0, 1)
        sim = np.where(out <= 0.0031308, 12.92 * out, 1.055 * out ** (1 / 2.4) - 0.055)
        rows = (
            (0.4124564, 0.3575761, 0.1804375),
            (0.2126729, 0.7151522, 0.0721750),
            (0.0193339, 0.1191920, 0.9503041),
        )
        lin = np.where(sim <= 0.04045, sim / 12.92, ((sim + 0.055) / 1.055) ** 2.4)
        xyz = [float(np.dot(row, lin)) for row in rows]
        white = [sum(row) for row in rows]

        def f(t: float) -> float:
            return (
                t ** (1 / 3) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29
            )

        fx, fy, fz = (f(v / w) for v, w in zip(xyz, white, strict=True))
        return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)

    return ciede2000(lab(hex1), lab(hex2))


def test_eight_bit_rounding_moves_no_brand_pair_past_a_floor():
    # Measured 2026-12-21: on these tokens the uint8 path of
    # brettel_simulate_hex differs from the float path by at most 0.31 over
    # every brand pair of every variant under each deficiency, and changes no
    # verdict. The darker experimental palettes reach 0.39 and 0.48, and one
    # experimental pair sits 0.02 under a floor in uint8 and 0.07 over it in
    # float, so the bound pins these tokens and is no general limit.
    root = Path(__file__).resolve().parents[2] / "tokens"
    tokens = json.loads((root / "color-tokens.json").read_text(encoding="utf-8"))
    variants = tokens.get("variants", tokens)
    roles = ("primary", "primaryStrong", "accent", "accentStrong", "link", "text")
    worst = 0.0
    for variant in ("default", "protan", "deutan", "tritan"):
        brand = variants[variant]["brand"]
        colors = sorted({brand[r] for r in roles if r in brand})
        for deficiency, floor in SIMULATED_DE2000_THRESHOLDS.items():
            for a, b in itertools.combinations(colors, 2):
                gate = simulated_de2000(a, b, deficiency)
                exact = _float_de2000(a, b, deficiency)
                worst = max(worst, abs(gate - exact))
                assert (gate >= floor) == (exact >= floor), (variant, a, b, deficiency)
    assert 0.05 < worst <= 0.35
