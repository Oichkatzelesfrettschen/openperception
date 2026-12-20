"""Tests for tools/terminal_palette.py.

Prediction recorded before the first run: the committed spec passes every
check (minimum simulated code-role distance 0.110 against a 0.10 floor), and
the earlier GNOME Console palette "Dracula OLED Daltonized" fails the
claude-ansi-roles tritan check (keyword~decorator, 0.056).

The falsification record (docs/terminal-palette-cvd-falsification.md) then
found that palette failing Brettel 1997 tritan at 0.092; the Brettel modes,
simulated contrast and diff-syntax checks guard that failure class, and
MACHADO_ONLY_PALETTE pins it.
"""

import json
import plistlib
import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import terminal_palette as tp


EARLIER_LIVERY = [
    "#000000",
    "#ce6118",
    "#84e38c",
    "#d6b608",
    "#6371ef",
    "#bd79bd",
    "#4abaef",
    "#bdbebd",
    "#848284",
    "#ce8242",
    "#b5fb9c",
    "#f7c310",
    "#868ac4",
    "#bd9ac6",
    "#84d3ff",
    "#ffffff",
]


# The palette searched under Machado 2009 at severity 1.0 alone.
MACHADO_ONLY_PALETTE = {
    "ansi": [
        "#000000",
        "#e88224",
        "#aee2a6",
        "#f3e205",
        "#4674fd",
        "#bf7ec7",
        "#40f9fe",
        "#b2b3af",
        "#7e7b79",
        "#fa9c52",
        "#c2f1bb",
        "#f9ef81",
        "#75c6ff",
        "#d69add",
        "#a4fcfe",
        "#e8e8e8",
    ],
    "roles": {
        "keyword": "#75c6ff",
        "type": "#40f9fe",
        "function": "#f3e205",
        "string": "#e88224",
        "number": "#bf7ec7",
        "constant": "#aee2a6",
        "comment": "#7e7b79",
        "plain": "#b2b3af",
    },
    "diff": {
        "diffAdded": "#092f52",
        "diffAddedDimmed": "#0a2036",
        "diffAddedWord": "#064172",
        "diffRemoved": "#4a2003",
        "diffRemovedDimmed": "#321707",
        "diffRemovedWord": "#672d00",
    },
}


def machado_only_spec(spec: dict) -> dict:
    bad = json.loads(json.dumps(spec))
    bad["ansi"] = MACHADO_ONLY_PALETTE["ansi"]
    bad["foreground"] = MACHADO_ONLY_PALETTE["roles"]["plain"]
    for name, color in MACHADO_ONLY_PALETTE["roles"].items():
        bad["codeRoles"][name]["color"] = color
    bad["diff"] = dict(MACHADO_ONLY_PALETTE["diff"])
    return bad


@pytest.fixture()
def spec():
    return tp.load_spec()


def test_committed_spec_passes(spec):
    failed = [f for f in tp.check(spec) if f.status == "FAIL"]
    assert failed == []


def test_earlier_livery_fails_tritan_code_roles(spec):
    bad = dict(spec)
    bad["ansi"] = EARLIER_LIVERY
    bad["foreground"] = "#c0c0c0"
    findings = {f.check: f for f in tp.check(bad)}
    tritan = findings["claude-ansi-roles/tritan"]
    assert tritan.status == "FAIL"
    assert tritan.detail == "keyword~decorator"
    assert tritan.value == pytest.approx(0.056, abs=0.002)


def test_machado_only_palette_fails_brettel_tritan(spec):
    findings = {f.check: f for f in tp.check(machado_only_spec(spec))}
    assert findings["code-roles/tritan"].status == "PASS"
    brettel = findings["code-roles/brettel-tritan"]
    assert brettel.status == "FAIL"
    assert brettel.detail == "function~constant"
    assert brettel.value == pytest.approx(0.092, abs=0.002)
    assert findings["contrast-protan/string"].status == "FAIL"
    assert findings["diff-syntax/diffAddedWord/number"].status == "FAIL"


def test_identical_colors_have_zero_distance():
    for mode in tp.VISION_MODES:
        assert tp.cvd_distance("#e88224", "#e88224", mode) == pytest.approx(0.0)


def test_red_green_pair_collapses_under_deutan():
    normal = tp.cvd_distance("#d55e00", "#009e73", "normal")
    deutan = tp.cvd_distance("#d55e00", "#009e73", "deutan")
    assert deutan < normal


def test_contrast_ratio_extremes():
    assert tp.contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert tp.contrast_ratio("#777777", "#777777") == pytest.approx(1.0)


DALTONLENS = tp.ROOT / "algorithms" / "DaltonLens-Python"


def test_matrices_match_daltonlens():
    if str(DALTONLENS) not in sys.path:
        sys.path.insert(0, str(DALTONLENS))
    simulate = pytest.importorskip("daltonlens.simulate")
    np = pytest.importorskip("numpy")
    table = {
        "protan": simulate.Deficiency.PROTAN,
        "deutan": simulate.Deficiency.DEUTAN,
        "tritan": simulate.Deficiency.TRITAN,
    }
    for name, deficiency in table.items():
        reference = simulate.machado_2009_matrices[deficiency][10]
        assert np.allclose(np.array(tp.MACHADO_2009_FULL[name]), reference)


def test_brettel_matches_daltonlens():
    if str(DALTONLENS) not in sys.path:
        sys.path.insert(0, str(DALTONLENS))
    simulate = pytest.importorskip("daltonlens.simulate")
    np = pytest.importorskip("numpy")
    sim = simulate.Simulator_Brettel1997()
    rng = np.random.default_rng(3)
    colors = rng.random((64, 3)).astype(np.float32)
    for name in ("protan", "deutan", "tritan"):
        deficiency = getattr(simulate.Deficiency, name.upper())
        reference = sim._simulate_dichromacy_linear_rgb(
            colors.reshape(1, -1, 3).copy(), deficiency
        )[0]
        ours = np.array(
            [tp.simulate(tuple(float(v) for v in c), f"brettel-{name}") for c in colors]
        )
        assert np.allclose(ours, np.clip(reference, 0.0, 1.0), atol=2e-4)


def test_committed_spec_holds_across_models_and_severities(spec):
    if str(DALTONLENS) not in sys.path:
        sys.path.insert(0, str(DALTONLENS))
    pytest.importorskip("numpy")
    pytest.importorskip("daltonlens.simulate")
    import terminal_palette_sweep as sweep

    dichromat = {"machado2009", "brettel1997", "vienot1999"}
    rows = [r for r in sweep.sweep(spec) if r["model"] in dichromat]
    worst = min(rows, key=lambda r: r["min"])
    assert worst["min"] >= spec["thresholds"]["minCvdDistance"], worst
    contrast = [r["lowTextContrast"][1] for r in rows if "lowTextContrast" in r]
    assert min(contrast) >= spec["thresholds"]["minTextContrast"]


def test_claude_theme_emitter(spec):
    theme = tp.emit_claude_theme(spec)
    assert theme["base"] == "dark-daltonized"
    assert theme["overrides"]["text"] == spec["foreground"]
    for key, value in spec["diff"].items():
        assert theme["overrides"][key] == value
    json.dumps(theme)


def test_tmtheme_parses_as_plist(spec):
    data = plistlib.loads(tp.emit_tmtheme(spec).encode("utf-8"))
    assert data["name"] == spec["name"]
    scopes = {entry.get("name"): entry for entry in data["settings"]}
    assert scopes["Comment"]["settings"]["fontStyle"] == "italic"
    assert scopes["Keyword"]["settings"]["fontStyle"] == "bold"


def test_kgx_livery_has_sixteen_colours(spec):
    text = tp.emit_kgx_livery(spec)
    colours = text.split("'colours': <[")[1].split("]>")[0]
    assert colours.count("(") == 16
    assert tp.livery_uuid(spec) in text


TRACKED_OUTPUTS = {
    "claude-theme": "claude-theme.json",
    "kgx-livery": "kgx-livery.gvariant",
    "tmtheme": "openperception-oled-daltonized.tmTheme",
    "mod-palette": "mod-palette.json",
}


@pytest.mark.parametrize(("target", "filename"), sorted(TRACKED_OUTPUTS.items()))
def test_tracked_outputs_match_generator(spec, target, filename):
    tracked = tp.ROOT / "tokens" / "terminal" / filename
    assert tracked.read_text(encoding="utf-8") == tp.EMITTERS[target](spec)


MOD_SOURCE = (
    tp.ROOT / "examples" / "terminal" / "claude-code-mod" / "hooks" / "register.tsx"
)


def test_mod_roles_match_palette(spec):
    import re

    block = MOD_SOURCE.read_text(encoding="utf-8").split("export const ROLES = ")[1]
    block = block.split(" as const")[0]
    found = {
        m.group(1): {"color": m.group(2), **({m.group(3): True} if m.group(3) else {})}
        for m in re.finditer(
            r'(\w+): \{\s*color: "(#[0-9a-f]{6})",?\s*(?:(bold|italic): true\s*)?\}',
            block,
        )
    }
    assert found == spec["codeRoles"]


def test_cli_check_exit_code(spec, tmp_path, capsys):
    assert tp.main(["check"]) == 0
    bad = dict(spec)
    bad["ansi"] = EARLIER_LIVERY
    bad["foreground"] = "#c0c0c0"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    assert tp.main(["--spec", str(path), "check"]) == 1
    capsys.readouterr()
