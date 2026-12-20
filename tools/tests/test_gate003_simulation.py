"""Tests for the Brettel 1997 CIEDE2000 checks of GATE-003.

Prediction recorded before the first run against the tokens of origin/main
f37fe36: the protan variant's primary-vs-accent and danger-vs-ally pairs
(#2E2AA1 against #B12179) measure about 8.9 under Brettel 1997 protan and
fail the floor of 10; every other simulated pair passes; the default and
mono variants get no simulated checks.
"""

import json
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

# Sharma, Wu and Dalal (2005), test pairs 1, 7, 17 and 25.
SHARMA_PAIRS = (
    ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
    ((50.0, 0.0, 0.0), (50.0, -1.0, 2.0), 2.3669),
    ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
)


@pytest.mark.parametrize(("lab1", "lab2", "expected"), SHARMA_PAIRS)
def test_ciede2000_matches_sharma_reference(lab1, lab2, expected):
    assert ciede2000(lab1, lab2) == pytest.approx(expected, abs=1e-4)
    assert ciede2000(lab2, lab1) == pytest.approx(expected, abs=1e-4)


def test_thresholds_match_spec():
    assert SIMULATED_DE2000_THRESHOLDS == {
        "protan": 10.0,
        "deutan": 10.0,
        "tritan": 8.0,
    }


def test_brettel_collapses_a_protan_confusion_pair():
    # Red and green of equal luminance land close together for a protan viewer.
    normal = ciede2000((53.2, 80.1, 67.2), (46.2, -51.7, 49.9))
    assert simulated_de2000("#FF0000", "#00A000", "protan") < normal / 2
    white = brettel_simulate_hex("#FFFFFF", "protan")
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
    assert check.value == pytest.approx(8.9, abs=0.3)
    assert checks["protan/primary-vs-accent"].status == Status.PASS


def test_adjusted_protan_primary_passes_brettel_protan(tmp_path):
    checks = _checks(tmp_path, _variant_tokens("#281F97", "#B12179"))
    check = checks["protan/primary-vs-accent/brettel-protan"]
    assert check.status == Status.PASS
    assert check.value >= 10.5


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
