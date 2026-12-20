"""Tests for tools/terminal_palette.py.

Prediction recorded before the first run: the committed spec passes every
check (minimum simulated code-role distance 0.110 against a 0.10 floor), and
the earlier GNOME Console palette "Dracula OLED Daltonized" fails the
claude-ansi-roles tritan check (keyword~decorator, 0.056).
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


def test_matrices_match_daltonlens():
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