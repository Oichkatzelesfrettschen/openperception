"""Tests for the theme-family ports, the first-principles explorer and previews."""

from __future__ import annotations

import itertools
import json
import math
import re
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
DALTONLENS = ROOT / "algorithms" / "DaltonLens-Python"
if str(DALTONLENS) not in sys.path:
    sys.path.insert(0, str(DALTONLENS))

np = pytest.importorskip("numpy")
pytest.importorskip("daltonlens.simulate")

import terminal_palette as tp  # noqa: E402
import terminal_palette_explorer as tx  # noqa: E402
import terminal_palette_family as tf  # noqa: E402


FAMILY_SPECS = (
    "terminal-oled-daltonized-soft.json",
    "terminal-dracula-daltonized.json",
    "terminal-catppuccin-daltonized.json",
    "terminal-consensus-daltonized.json",
)


@pytest.mark.parametrize("name", FAMILY_SPECS)
def test_family_spec_meets_every_floor(name):
    spec = tp.load_spec(ROOT / "tokens" / name)
    findings = tp.check(spec)
    failed = [f for f in findings if f.status == "FAIL"]
    assert not failed, failed
    assert any(f.check.startswith("achromat-style/") for f in findings)
    # A family file may add floors but never weaken the adopted ones.
    canonical = tp.load_spec()["thresholds"]
    assert {k: spec["thresholds"][k] for k in canonical} == canonical
    assert spec["thresholds"]["minAchromatDistance"] == 0.05


@pytest.mark.parametrize("name", FAMILY_SPECS)
def test_family_spec_holds_across_models_and_severities(name):
    import terminal_palette_sweep as sweep

    spec = tp.load_spec(ROOT / "tokens" / name)
    rows = [
        r
        for r in sweep.sweep(spec)
        if r["model"] in {"machado2009", "brettel1997", "vienot1999"}
    ]
    assert min(r["min"] for r in rows) >= spec["thresholds"]["minCvdDistance"]
    contrast = [r["lowTextContrast"][1] for r in rows if "lowTextContrast" in r]
    assert contrast
    assert min(contrast) >= spec["thresholds"]["minTextContrast"]


FAMILY_OUTPUTS = {
    "terminal-oled-daltonized-soft.json": "openperception-oled-daltonized-soft",
    "terminal-dracula-daltonized.json": "dracula-daltonized-oled",
    "terminal-catppuccin-daltonized.json": "catppuccin-daltonized-oled",
    "terminal-consensus-daltonized.json": "consensus-daltonized-oled",
}


@pytest.mark.parametrize("name", FAMILY_SPECS)
@pytest.mark.parametrize(
    "target", ["claude-theme", "kgx-livery", "tmtheme", "mod-palette"]
)
def test_family_outputs_match_generator(name, target):
    slug = FAMILY_OUTPUTS[name]
    filename = {
        "claude-theme": "claude-theme.json",
        "kgx-livery": "kgx-livery.gvariant",
        "tmtheme": f"{slug}.tmTheme",
        "mod-palette": "mod-palette.json",
    }[target]
    spec = tp.load_spec(ROOT / "tokens" / name)
    tracked = ROOT / "tokens" / "terminal" / slug / filename
    assert tracked.read_text(encoding="utf-8") == tp.EMITTERS[target](spec)


def identity_violations(spec: dict) -> list[tuple[str, str, float]]:
    """Roles outside the spec's recorded hue band and chroma limits."""
    import terminal_palette_search as tps

    band = spec["anchor"]["hueBand"]
    scale, add = spec["anchor"]["chromaCeiling"]
    # A build tolerance lets each identity block, scaled by 10, fall short by
    # tolerance / 10 in Oklab chroma.
    slack = spec["anchor"].get("acceptTolerance", 0.0) / 10
    out = []
    for role, record in spec["anchor"]["roles"].items():
        lin = np.array([tp.linear_rgb(spec["codeRoles"][role]["color"])])
        _, chroma, hue = tps.linear_to_lch(lin)[0]
        _, c0, h0 = record["anchorLch"]
        # Hex rounding moves chroma and hue by under 0.003 and 1 degree.
        if c0 >= tf.CHROMATIC:
            turn = abs((math.degrees(hue) - h0 + 180) % 360 - 180)
            if turn > band + 1 + math.degrees(slack / max(chroma, 1e-9)):
                out.append((role, "hue", turn))
            if chroma > max(scale * c0, c0 + add) + 0.003 + slack:
                out.append((role, "ceiling", chroma))
            held = chroma
            if spec["anchor"].get("chromaFloor", "radial") == "radial":
                held = chroma * math.cos(math.radians(turn))
            if held < tf.IDENTITY_CHROMA * c0 - 0.003 - slack:
                out.append((role, "floor", held))
        elif chroma > max(tf.PLAIN_CHROMA, c0) + 0.003 + slack:
            out.append((role, "neutral", chroma))
    return out


@pytest.mark.parametrize("name", FAMILY_SPECS)
def test_family_spec_stays_inside_its_recorded_identity_level(name):
    spec = tp.load_spec(ROOT / "tokens" / name)
    assert identity_violations(spec) == []


def test_identity_level_check_rejects_a_tighter_ceiling_than_built():
    # The consensus type role needs the loosest ceiling; recorded against the
    # next-tighter level, its chroma lies outside.
    spec = tp.load_spec(ROOT / "tokens" / FAMILY_SPECS[3])
    spec["anchor"]["chromaCeiling"] = [2.0, 0.06]
    assert ("type", "ceiling") in {(r, k) for r, k, _ in identity_violations(spec)}


@pytest.mark.parametrize("name", FAMILY_SPECS)
def test_independent_recomputation_agrees(name):
    pytest.importorskip("colour")
    import terminal_palette_crosscheck as xc

    spec = tp.load_spec(ROOT / "tokens" / name)
    other = xc.crosscheck(spec)
    roles = {r: v["color"] for r, v in spec["codeRoles"].items()}
    for deficiency, key in zip(
        xc.DEFICIENCIES, ("protan", "deutan", "tritan"), strict=True
    ):
        mine = tp.min_pair(roles, key)
        assert other[deficiency]["oklab"][0] == pytest.approx(mine[0], abs=2e-4)
        assert other[deficiency]["oklab"][1] == mine[1]


def test_achromat_style_rejects_same_style_roles_of_equal_gray():
    spec = tp.load_spec(ROOT / "tokens" / FAMILY_SPECS[1])
    spec["codeRoles"]["number"] = dict(spec["codeRoles"]["function"])
    spec["codeRoles"]["number"]["color"] = spec["codeRoles"]["function"]["color"]
    failed = {f.check for f in tp.check(spec) if f.status == "FAIL"}
    assert "achromat-style/function~number" in failed


def test_anchor_merges_hue_on_the_circle():
    # Two flavors 10 degrees either side of 0: the arithmetic mean of the
    # angles is 180 degrees, the circular mean 0.
    hues = np.radians([350.0, 10.0])
    assert math.degrees(tf.circular_mean(hues, np.ones(2))) == pytest.approx(
        0, abs=1e-9
    )


def test_anchor_merges_dark_flavors_on_the_circle():
    def flavor(dark: bool, hue: float) -> dict:
        lch = np.array([[0.75, 0.12, math.radians(hue)]])
        color = tps_to_hex(lch)
        return {"dark": dark, "colors": {"x": color}}

    family = {
        "flavors": {
            "a": flavor(True, 350.0),
            "b": flavor(True, 10.0),
            "light": flavor(False, 180.0),
        },
        "roles": {"keyword": {"color": "x"}},
        "ansi": {"1": "x"},
        "diff": {"added": "x"},
    }
    _, chroma, hue = tf.anchor(family)["x"]
    assert abs((math.degrees(hue) + 180) % 360 - 180) < 1.0
    assert chroma == pytest.approx(0.12, abs=0.005)


def tps_to_hex(lch: np.ndarray) -> str:
    import terminal_palette_search as tps

    return tps.to_hex(tps.lch_to_linear(lch))[0]


def test_consensus_votes_once_per_family():
    families = [
        json.loads((ROOT / "tokens" / "upstream" / f).read_text(encoding="utf-8"))
        for f in ("dracula.json", "catppuccin.json")
    ]
    merged = tf.consensus(families)
    assert set(merged["flavors"]) == {"Dracula", "Catppuccin"}
    assert set(merged["roles"]) == set(tf.ROLE_NAMES)
    keyword = tf.anchor(merged)["keyword"]
    sources = [tf.anchor(f)[f["roles"]["keyword"]["color"]] for f in families]

    # On the circle: the merged hue lies on the shorter arc between the votes.
    def turn(x: float, y: float) -> float:
        return abs((math.degrees(x - y) + 180) % 360 - 180)

    arc = turn(sources[0][2], sources[1][2])
    assert turn(keyword[2], sources[0][2]) <= arc + 1e-9
    assert turn(keyword[2], sources[1][2]) <= arc + 1e-9


def test_identity_band_constraint_fails_outside_the_band():
    pytest.importorskip("scipy")
    family = json.loads((ROOT / "tokens" / "upstream" / "dracula.json").read_text())
    thresholds = dict(tp.load_spec()["thresholds"], minAchromatDistance=0.05)
    problem = tf.Problem(family, thresholds, band=10.0)
    x = problem.start(None).reshape(-1, 3)
    k = int(problem.chromatic[0])
    _, a, b = x[k]
    turn = math.radians(30)
    x[k, 1:] = [
        a * math.cos(turn) - b * math.sin(turn),
        a * math.sin(turn) + b * math.cos(turn),
    ]
    assert problem.identity(problem.start(None)).min() >= -1e-9
    assert problem.identity(x.ravel()).min() < 0
    assert np.isfinite(problem.constraints(x.ravel())).all()


def test_radial_floor_is_stricter_than_the_chroma_floor():
    pytest.importorskip("scipy")
    family = json.loads((ROOT / "tokens" / "upstream" / "dracula.json").read_text())
    thresholds = dict(tp.load_spec()["thresholds"], minAchromatDistance=0.05)
    radial = tf.Problem(family, thresholds, band=45.0, floor="radial")
    chroma = tf.Problem(family, thresholds, band=45.0, floor="chroma")
    x = radial.start(None).reshape(-1, 3)
    k = int(radial.chromatic[0])
    c0 = radial.target[k, 1]
    h0 = math.atan2(x[k, 2], x[k, 1]) + math.radians(40)
    # 0.6 of the anchor chroma, 40 degrees off: 0.46 along the anchor.
    x[k, 1:] = [0.6 * c0 * math.cos(h0), 0.6 * c0 * math.sin(h0)]
    assert radial.identity(x.ravel()).min() < 0
    assert chroma.identity(x.ravel()).min() >= -1e-9
    with pytest.raises(ValueError):
        tf.Problem(family, thresholds, floor="tangent")


def test_universal_chromatic_axis_is_orange_azure():
    axes = tx.best_axes(np.array(tp.linear_to_oklab(tp.linear_rgb("#7f7f7f"))))
    first, second, third = axes
    assert first["lightnessShare"] > 0.99
    assert 55 <= second["chromaticHue"] <= 70
    assert second["worstGain"] > 0.8
    assert third["worstGain"] < 0.5


def test_hue_survival_peaks_on_the_orange_azure_axis():
    rows = tx.survival(0.8, 0.1)
    best = max(rows, key=lambda r: r["worstDichromat"])
    assert 55 <= best["hue"] <= 70 or 235 <= best["hue"] <= 250
    assert min(r["worstDichromat"] for r in rows) < 0.1


def test_preview_renders_one_row_per_palette(tmp_path):
    pytest.importorskip("PIL")
    import terminal_palette_preview as preview

    out = tmp_path / "preview.png"
    assert (
        preview.main(
            ["--spec", str(ROOT / "tokens" / FAMILY_SPECS[0]), "--out", str(out)]
        )
        == 0
    )
    from PIL import Image

    with Image.open(out) as img:
        assert img.width == 5 * preview.WIDTH + 16


def _dracula_problem() -> tuple[dict, dict, tf.Problem]:
    family = json.loads((ROOT / "tokens" / "upstream" / "dracula.json").read_text())
    spec = tp.load_spec(ROOT / "tokens" / "terminal-dracula-daltonized.json")
    return family, spec, tf.Problem(family, spec["thresholds"])


def test_dracula_diff_matches_its_family_search():
    family, spec, problem = _dracula_problem()
    assert "diffSearch" in family
    assert (
        tf.family_diff(problem, spec["codeRoles"], spec["foreground"]) == spec["diff"]
    )


def _green_pink(family: dict) -> dict:
    """The Dracula family with its own green and pink diff anchors searched
    jointly: no added hue override and no pinned removed bands."""
    family = json.loads(json.dumps(family))
    for key in ("addedHue", "addedBand", "removedFixed"):
        family["diffSearch"].pop(key)
    return family


def test_dracula_diff_keeps_its_hues_inside_their_bands():
    import terminal_palette_search as tps

    family, spec, _ = _dracula_problem()
    rule = family["diffSearch"]
    for key, color in spec["diff"].items():
        if "Removed" in key:
            assert color == rule["removedFixed"][key]
            continue
        _, _, hue = tps.linear_to_lch(np.array([tp.linear_rgb(color)]))[0]
        # Rounding to hex moves a dark background's hue by under one degree.
        gap = abs((math.degrees(hue) - rule["addedHue"] + 180) % 360 - 180)
        assert gap <= rule["addedBand"] + 1, (key, color)


def _lightness(color: str) -> float:
    return float(tp.linear_to_oklab(tp.linear_rgb(color))[0])


def test_anchored_diff_darkens_the_recorded_side_by_its_offset():
    family, spec, _ = _dracula_problem()
    family = _green_pink(family)
    levels = family["diffSearch"]["levels"]
    diff = tf.search_anchored_diff(
        tf.Problem(family, spec["thresholds"]), spec["codeRoles"], spec["foreground"]
    )
    for added, removed in tf.DIFF_LIGHTNESS:
        top, offset = levels[added]["lightness"], levels[added]["offset"]
        assert abs(_lightness(diff[added]) - top) < 0.005
        assert abs(_lightness(diff[removed]) - (top - offset)) < 0.005


def test_dracula_spec_diff_is_the_salient_pair_off_black():
    family, spec, _ = _dracula_problem()
    assert family["diffSearch"]["objective"] == "salient"
    diff = spec["diff"]
    # The least-chroma anchored pair left removed at L 0.18 (#1a0a20).
    assert _lightness(diff["diffRemoved"]) >= 0.28
    assert min(_lightness(v) for v in diff.values()) >= tf.DIFF_MIN_LEVEL - 0.005
    problem = tf.Problem(family, spec["thresholds"])
    assert diff == tf.family_diff(problem, spec["codeRoles"], spec["foreground"])


@pytest.mark.parametrize("dark", ["added", "removed"])
def test_anchored_diff_darkens_the_named_side(monkeypatch, dark):
    family, spec, _ = _dracula_problem()
    family = _green_pink(family)
    family["diffSearch"]["darkSide"] = dark
    calls = []
    # Empty grids stop the search at its first level, after both sides ran.
    monkeypatch.setattr(tf, "_diff_grid", lambda *a: calls.append(a[3]) or [])
    with pytest.raises(ValueError, match="contrast floors"):
        tf.search_anchored_diff(
            tf.Problem(family, spec["thresholds"]),
            spec["codeRoles"],
            spec["foreground"],
        )
    level = family["diffSearch"]["levels"]["diffAddedDimmed"]
    top, low = level["lightness"], level["lightness"] - level["offset"]
    assert calls == ([low, top] if dark == "added" else [top, low])


def test_anchored_diff_rejects_green_and_red_at_equal_lightness():
    family, spec, _ = _dracula_problem()
    family = dict(_green_pink(family), diff={"added": "green", "removed": "red"})
    rule = json.loads(json.dumps(family["diffSearch"]))
    for level in rule["levels"].values():
        level["offset"] = 0.0
    family["diffSearch"] = rule
    problem = tf.Problem(family, spec["thresholds"])
    with pytest.raises(ValueError, match="no diff pair"):
        tf.search_anchored_diff(problem, spec["codeRoles"], spec["foreground"])


def test_anchored_diff_refuses_overlapping_bands():
    family, spec, _ = _dracula_problem()
    family = _green_pink(family)
    # Green and pink anchors sit 161.2 degrees apart; 85-degree bands overlap.
    family["diffSearch"]["hueBand"] = 85.0
    problem = tf.Problem(family, spec["thresholds"])
    with pytest.raises(ValueError, match="bands overlap"):
        tf.search_anchored_diff(problem, spec["codeRoles"], spec["foreground"])


def test_claude_status_colors_stay_apart_and_readable():
    _, spec, _ = _dracula_problem()
    ui, t = spec["claudeUi"], spec["thresholds"]
    status = [ui["success"], ui["error"], ui["warning"]]
    for color in status:
        assert tp.contrast_ratio(color, spec["background"]) >= t["minDimContrast"]
    for a, b in ((0, 1), (0, 2), (1, 2)):
        for mode in tp.VISION_MODES:
            assert tp.cvd_distance(status[a], status[b], mode) >= t["minCvdDistance"]


def test_diff_subcommand_refuses_a_dim_role_mismatch(tmp_path):
    _, spec, _ = _dracula_problem()
    spec = json.loads(json.dumps(spec))
    spec["dimRoles"] = [*spec["dimRoles"], "keyword"]
    altered = tmp_path / "spec.json"
    altered.write_text(json.dumps(spec), encoding="utf-8")
    family = ROOT / "tokens" / "upstream" / "dracula.json"
    with pytest.raises(SystemExit, match="dimRoles"):
        tf.main(["diff", "--family", str(family), "--spec", str(altered)])


def test_claude_status_colors_take_their_ansi_slots():
    family, spec, _ = _dracula_problem()
    assert family["claudeStatus"]
    for key, slot in family["claudeStatus"].items():
        assert spec["claudeUi"][key] == spec["ansi"][slot]
    base = {"success": "#000001", "other": "#000002"}
    ui = tf.claude_ui(base, {"claudeStatus": {"success": 2}}, spec["ansi"])
    assert ui == {"success": spec["ansi"][2], "other": "#000002"}
    assert base["success"] == "#000001"


GRAY = "#282a36"


def test_placements_leave_a_pair_alone_against_black():
    assert tf.pair_placements(0.271, 0.181, 0.0) == [(0.271, 0.181)]
    assert tf.single_placements(0.271, 0.0) == [0.271]


def test_pair_placements_clear_the_background_and_never_shrink_the_offset():
    bg = tp.linear_rgb(GRAY)
    import terminal_palette_search as tps

    lb = float(tps.to_oklab(np.array([bg]))[0, 0])
    for l_added, l_removed in ((0.271, 0.181), (0.29, 0.22), (0.221, 0.131)):
        options = tf.pair_placements(l_added, l_removed, lb)
        assert options
        for added, removed in options[:1]:
            assert tf.clear_of(added, lb) and tf.clear_of(removed, lb)
            assert added - removed >= l_added - l_removed - 1e-12
        for added, removed in options:
            assert tf.clear_of(added, lb) and tf.clear_of(removed, lb)
            assert removed >= tf.DIFF_MIN_LEVEL


def test_single_placement_prefers_the_lighter_edge_then_the_darker():
    assert tf.single_placements(0.271, 0.29) == pytest.approx([0.33, 0.25])
    # A level that must clear the one before it by 0.084 keeps that clearance
    # below the background too.
    assert tf.single_placements(0.271, 0.29, 0.084) == pytest.approx([0.374, 0.206])


def test_problem_background_sets_the_contrast_reference():
    family, spec, _ = _dracula_problem()
    black = tf.Problem(family, spec["thresholds"])
    gray = tf.Problem(family, spec["thresholds"], background=GRAY)
    assert black.bg_y == 0.0
    assert gray.bg_y == pytest.approx(tp.relative_luminance(GRAY))
    x = black.start(None)
    # The same colors read lower against a lighter background, in every block.
    g, b = gray.constraints(x), black.constraints(x)
    # Role contrast falls on the lighter background; the glare cap block rises.
    assert (g < b - 1e-6).any() and (g > b + 1e-6).any()
    assert gray.bg_seen.shape[1] == 1


def test_glare_cap_follows_the_background():
    white = np.array([0.92, 0.0, 0.0])
    capped = tf.glare_capped(white, 8.0, 0.0, GRAY)
    assert tp.contrast_ratio(tf.to_hex(capped), GRAY) <= 8.0
    assert tp.contrast_ratio(tf.to_hex(white), GRAY) > 8.0
    assert tf.glare_capped(white, 100.0, 0.0, GRAY) is white


def test_ansi_slot_zero_is_the_background():
    family, spec, _ = _dracula_problem()
    problem = tf.Problem(family, spec["thresholds"], background=GRAY)
    lch = problem.start(None)
    lch = problem.lch(lch)
    assert tf.build_ansi(problem, lch)[0] == GRAY
    black = tf.Problem(family, spec["thresholds"])
    assert tf.build_ansi(black, black.lch(black.start(None)))[0] == "#000000"


def test_build_refuses_a_malformed_background(capsys):
    with pytest.raises(SystemExit):
        tf.main(
            [
                "build",
                "--family",
                str(ROOT / "tokens" / "upstream" / "dracula.json"),
                "--background",
                "gray",
            ]
        )
    assert "not #rrggbb" in capsys.readouterr().err


def test_harmony_figures_read_the_emitted_hex():
    import terminal_palette_harmony as th

    spec = tp.load_spec(ROOT / "tokens" / "terminal-dracula-daltonized.json")
    f = th.figures(spec)
    assert f["background"] == "#000000" and f["backgroundLightness"] == 0.0
    assert f["minRoleContrast"] >= spec["thresholds"]["minDimContrast"]
    assert 0 < f["hueEvenness"] <= 1
    assert all(d["step"] > 0 for d in f["diff"].values())
    assert th.hue_gaps(np.radians([0, 90, 180, 270])).tolist() == pytest.approx(
        [90] * 4
    )
    table = th.markdown([f])
    assert "| min \\|diff step\\| |" in table
    # Escaped bars keep the header, the delimiter and each row at one cell count.
    widths = {len(re.split(r"(?<!\\)\|", line)) for line in table.splitlines()}
    assert widths == {11}
    assert set(f["diffHarmony"]) == {"line", "dimmed", "word"}


# Eqs. (3) to (9) by hand for L*, C*, h of (79.2, 61.4, 88) and (35.8, 33.5, 266):
# HC -0.488750, HL 0.301747, yellow HSY 0.062657, blue HSY 0.086571.
OU_LUO_YELLOW_BLUE = -0.037775


def test_ou_luo_harmony_of_two_neutral_grays():
    import terminal_palette_harmony as th

    # Two L* 50 grays: HC 0.53 tanh(0.8) + 0.04, HL from Lsum 100 and dL 0,
    # and a hue term scaled by EC = 0.5 + 0.5 tanh(-2) at chroma 0, hue 0.
    assert th.ou_luo_lch((50, 0, 0), (50, 0, 0)) == pytest.approx(0.251426, abs=1e-6)
    blue, purple = (35.8, 33.5, 266), (35.7, 43.8, 327)
    assert th.ou_luo_lch(blue, purple) == pytest.approx(th.ou_luo_lch(purple, blue))
    # Equal hue harmonizes more than a near-complementary hue at equal L, C.
    same = th.ou_luo_lch((40, 30, 266), (60, 30, 266))
    apart = th.ou_luo_lch((40, 30, 266), (60, 30, 86))
    assert same > apart
    assert th.ou_luo("#540e40", "#0e1781") == pytest.approx(
        th.ou_luo("#0e1781", "#540e40")
    )
    # The yellow effect: a light yellow harmonizes and a dark one does not,
    # against the same partner (Eq. 8 peaks at hue 90, scaled by L*).
    partner = (57.6, 24.5, 265)
    light = th.ou_luo_lch((79.2, 61.4, 88), partner)
    dark = th.ou_luo_lch((34.0, 61.4, 88), partner)
    assert light - dark > 0.5
    # A hand evaluation of Eqs. (3) to (9) for a vivid yellow and a vivid blue.
    assert th.ou_luo_lch((79.2, 61.4, 88), (35.8, 33.5, 266)) == pytest.approx(
        OU_LUO_YELLOW_BLUE, abs=1e-6
    )


def test_stronger_diff_level_clears_the_level_below_it():
    # Against a background of lightness 0.243 the dimmed and line levels both
    # fall inside the clearance band; the line level then clears the dimmed
    # level it follows by the level gap.
    lb = 0.243
    dimmed = tf.single_placements(0.221, lb)[0]
    line = tf.single_placements(0.271, lb, abs(dimmed - lb) + tf.DIFF_LEVEL_GAP)[0]
    assert dimmed == pytest.approx(lb + tf.DIFF_MIN_STEP)
    assert line - dimmed == pytest.approx(tf.DIFF_LEVEL_GAP)
    # Against black the nominal levels already differ by more than the gap.
    assert tf.single_placements(0.271, 0.0, 0.221 + tf.DIFF_LEVEL_GAP) == [0.271]
    assert tf.single_placements(0.31, 0.0, 0.271 + tf.DIFF_LEVEL_GAP) == [0.31]


def test_build_widens_margins_when_the_emitted_spec_fails_check(monkeypatch):
    seen = []

    def fake(family, base, seeds, iters, tolerance, background, boost):
        seen.append(boost)
        if boost < 2.0:
            raise tf.CheckFailed("rounded hex misses a floor")
        return {"anchor": {}}

    monkeypatch.setattr(tf, "build_at", fake)
    spec = tf.build({}, {}, [0], 1)
    assert seen == [1.0, 2.0] and spec["anchor"]["marginBoost"] == 2.0
    monkeypatch.setattr(
        tf, "build_at", lambda *a: (_ for _ in ()).throw(tf.CheckFailed("x"))
    )
    with pytest.raises(tf.CheckFailed):
        tf.build({}, {}, [0], 1)


def test_problem_margins_scale_with_the_boost():
    family, spec, _ = _dracula_problem()
    wide = tf.Problem(family, spec["thresholds"], boost=4.0)
    assert wide.sep_margin == pytest.approx(1.12)
    assert tf.Problem(family, spec["thresholds"]).sep_margin == tf.SEPARATION_MARGIN


def _oklch_chroma(hex_color):
    import terminal_palette_search as tps

    lab = tps.to_oklab(np.array([tp.linear_rgb(hex_color)]))[0]
    return math.hypot(lab[1], lab[2])


def test_anchored_diff_keeps_the_family_minimum_chroma(tmp_path):
    _, spec, _ = _dracula_problem()
    # Looser floors let the least-chroma search settle near gray (about
    # 0.02 at these floors); the family's minChroma holds it up.
    spec = json.loads(json.dumps(spec))
    spec["thresholds"].update({"minTextContrast": 6.5, "minCvdDistance": 0.09})
    family = json.loads(
        (ROOT / "tokens" / "upstream" / "dracula.json").read_text(encoding="utf-8")
    )
    # The family records the salient objective; this test holds the anchored one.
    family["diffSearch"].pop("objective", None)
    family["diffSearch"]["minChroma"] = 0.04
    spec_path, family_path, out = (tmp_path / n for n in ("s.json", "f.json", "o.json"))
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    family_path.write_text(json.dumps(family), encoding="utf-8")
    args = ["--family", str(family_path), "--spec", str(spec_path)]
    tf.main(["diff", *args, "--out", str(out)])
    built = json.loads(out.read_text(encoding="utf-8"))
    assert not [f for f in tp.check(built) if f.status == "FAIL"]
    # Hex rounding moves Oklch chroma by under 0.005 at these lightnesses.
    chroma = {
        k: round(_oklch_chroma(v), 4)
        for k, v in built["diff"].items()
        if k.startswith("diff")
    }
    assert min(chroma.values()) >= 0.035, chroma


def test_salient_diff_lifts_every_band_off_the_terminal(tmp_path):
    _, spec, _ = _dracula_problem()
    family = json.loads(
        (ROOT / "tokens" / "upstream" / "dracula.json").read_text(encoding="utf-8")
    )
    family["diffSearch"].update(objective="salient", minChroma=0.04)
    spec_path, family_path, out = (tmp_path / n for n in ("s.json", "f.json", "o.json"))
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    family_path.write_text(json.dumps(family), encoding="utf-8")
    args = ["--family", str(family_path), "--spec", str(spec_path)]
    tf.main(["diff", *args, "--out", str(out)])
    built = json.loads(out.read_text(encoding="utf-8"))
    assert not [f for f in tp.check(built) if f.status == "FAIL"]
    import terminal_palette_search as tps

    def lightness(hex_color):
        return float(tps.to_oklab(np.array([tp.linear_rgb(hex_color)]))[0, 0])

    diff = built["diff"]
    # The least-chroma anchored search leaves the removed line band at L 0.18,
    # near black on an OLED terminal.
    assert lightness(diff["diffRemoved"]) >= 0.22, diff
    floor = max(tf.DIFF_MIN_STEP, tf.DIFF_MIN_LEVEL)
    assert min(lightness(v) for v in diff.values()) >= floor - 0.005, diff


def _salience(problem, hex_color):
    import terminal_palette_search as tps

    seen = problem.models.apply(np.array([tp.linear_rgb(hex_color)])).reshape(-1, 3)
    bg = problem.models.apply(np.array([tp.linear_rgb(problem.background)]))
    return float(
        np.linalg.norm(
            tps.to_oklab(seen) - tps.to_oklab(bg.reshape(-1, 3)), axis=1
        ).min()
    )


@pytest.mark.parametrize("pinned", [False, True])
def test_salient_diff_keeps_the_dimmed_level_off_black(pinned):
    family, spec, _ = _dracula_problem()
    problem = tf.Problem(family if pinned else _green_pink(family), spec["thresholds"])
    diff = tf.search_salient_diff(problem, spec["codeRoles"], spec["foreground"])
    salience = {k: _salience(problem, v) for k, v in diff.items()}
    # Capping both bands of a level under the weaker band of the level above
    # left dimmed added at #010d01, salience 0.141, on black.
    assert min(salience.values()) >= 0.2, diff
    for side in ("Added", "Removed"):
        word, line, dimmed = (
            salience[f"diff{side}{level}"] for level in ("Word", "", "Dimmed")
        )
        assert word >= line + tf.DIFF_SALIENCE_GAP - 1e-3, diff
        assert line >= dimmed + tf.DIFF_SALIENCE_GAP - 1e-3, diff


@pytest.mark.parametrize("empty", ["added", "removed"])
def test_salient_diff_refuses_an_empty_side(monkeypatch, empty):
    family, spec, _ = _dracula_problem()
    problem = tf.Problem(_green_pink(family), spec["thresholds"])
    models = problem.models.apply(np.zeros((1, 3))).shape[0]
    one = (np.zeros((1, 3)), np.zeros((models, 1, 3)), np.ones(1), np.zeros(1))
    none = (np.zeros((0, 3)), np.zeros((models, 0, 3)), np.zeros(0), np.zeros(0))
    # An empty removed side reached np.argmax on an empty sequence, and an
    # empty added side np.concatenate of no blocks, before the guard.
    sides = iter([none, one] if empty == "added" else [one, none])
    monkeypatch.setattr(tf, "_salient_side", lambda *a: next(sides))
    with pytest.raises(ValueError, match="no diff pair meets the floors"):
        tf.search_salient_diff(problem, spec["codeRoles"], spec["foreground"])


def test_pinned_removed_diff_keeps_the_pinned_bands():
    import terminal_palette_search as tps

    family, spec, _ = _dracula_problem()
    pins = family["diffSearch"]["removedFixed"]
    problem = tf.Problem(family, spec["thresholds"])
    diff = tf.search_salient_diff(problem, spec["codeRoles"], spec["foreground"])
    rule = family["diffSearch"]
    # Before removedFixed the joint search with a blue added anchor moved the
    # removed line band out of mauve to a brown, #491f22.
    assert {k: v for k, v in diff.items() if "Removed" in k} == {
        k: v.lower() for k, v in pins.items()
    }
    floor = problem.t["minCvdDistance"]
    for added, removed in tf.DIFF_LIGHTNESS:
        _, _, hue = tps.linear_to_lch(np.array([tp.linear_rgb(diff[added])]))[0]
        gap = abs((math.degrees(hue) - rule["addedHue"] + 180) % 360 - 180)
        assert gap <= rule["addedBand"] + 1, (added, diff[added])
        seen = problem.models.apply(
            np.array([tp.linear_rgb(diff[added]), tp.linear_rgb(diff[removed])])
        )
        lab = tps.to_oklab(seen.reshape(-1, 3)).reshape(seen.shape)
        assert np.linalg.norm(lab[:, 0] - lab[:, 1], axis=1).min() >= floor, added


@pytest.mark.parametrize(
    ("key", "color", "reason"),
    [
        ("diffRemoved", "#a0a0a0", "misses the diff contrast floors"),
        ("diffRemovedDimmed", "#540e40", "less than"),
    ],
)
def test_pinned_removed_diff_refuses_a_pin_off_its_floors(key, color, reason):
    family, spec, _ = _dracula_problem()
    family = json.loads(json.dumps(family))
    # A light gray drops the plain text under 4.5:1; a dimmed pin equal to the
    # line pin leaves no salience step between them.
    family["diffSearch"]["removedFixed"][key] = color
    problem = tf.Problem(family, spec["thresholds"])
    with pytest.raises(ValueError, match=reason):
        tf.search_salient_diff(problem, spec["codeRoles"], spec["foreground"])


def test_pinned_removed_diff_names_every_removed_level():
    family, spec, _ = _dracula_problem()
    family = json.loads(json.dumps(family))
    del family["diffSearch"]["removedFixed"]["diffRemovedWord"]
    problem = tf.Problem(family, spec["thresholds"])
    with pytest.raises(ValueError, match="it must name"):
        tf.search_salient_diff(problem, spec["codeRoles"], spec["foreground"])


@pytest.mark.parametrize("pinned", [False, True])
def test_salient_diff_holds_the_added_side_in_its_chroma_range(pinned):
    import terminal_palette_search as tps

    family, spec, _ = _dracula_problem()
    pins = family["diffSearch"]["removedFixed"]
    family = _green_pink(family)
    if pinned:
        family["diffSearch"]["removedFixed"] = pins
    problem = tf.Problem(family, spec["thresholds"])

    def added_chroma(diff: dict) -> list[float]:
        return [
            float(tps.linear_to_lch(np.array([tp.linear_rgb(diff[key])]))[0][1])
            for key, _ in tf.DIFF_LIGHTNESS
        ]

    free = tf.family_diff(problem, spec["codeRoles"], spec["foreground"])
    # Without the range the green side takes more chroma than a green-gray holds.
    assert max(added_chroma(free)) > 0.05
    # The range sits under the family's minChroma, so either bound alone fails.
    assert family["diffSearch"]["minChroma"] == 0.04
    family["diffSearch"]["addedChroma"] = [0.015, 0.025]
    diff = tf.family_diff(problem, spec["codeRoles"], spec["foreground"])
    # Rounding to hex moves a dark color's chroma by under 0.004.
    assert all(0.011 <= c <= 0.029 for c in added_chroma(diff)), diff
    assert not [f for f in tp.check({**spec, "diff": diff}) if f.status == "FAIL"]


def test_catppuccin_diff_is_its_family_search():
    # A family without addedChroma searches the grid it searched before the key.
    family = json.loads(
        (ROOT / "tokens" / "upstream" / "catppuccin.json").read_text("utf-8")
    )
    assert "addedChroma" not in family["diffSearch"]
    spec = tp.load_spec(ROOT / "tokens" / "terminal-catppuccin-daltonized.json")
    problem = tf.Problem(family, spec["thresholds"])
    diff = tf.family_diff(problem, spec["codeRoles"], spec["foreground"])
    assert diff == spec["diff"]


def test_default_added_side_stops_where_the_removed_side_stops(monkeypatch):
    family, spec, _ = _dracula_problem()
    problem = tf.Problem(_green_pink(family), spec["thresholds"])
    side, stops = tf._salient_side, []

    def spy(*args):
        stops.append(args[7] if len(args) > 7 else 0.2)
        return side(*args)

    monkeypatch.setattr(tf, "_salient_side", spy)
    tf.family_diff(problem, spec["codeRoles"], spec["foreground"])
    assert stops == [0.2, 0.2]


@pytest.mark.parametrize(
    "chroma",
    [[0.04, 0.02], [-0.01, 0.02], [0.04], [0.01, "x"], [0.01, math.inf], 0.02],
)
def test_salient_diff_refuses_a_malformed_chroma_range(chroma):
    family, spec, _ = _dracula_problem()
    family = _green_pink(family)
    family["diffSearch"]["addedChroma"] = chroma
    problem = tf.Problem(family, spec["thresholds"])
    with pytest.raises(ValueError, match="is not a chroma range"):
        tf.family_diff(problem, spec["codeRoles"], spec["foreground"])


def test_salient_diff_names_a_chroma_range_outside_the_gamut():
    family, spec, _ = _dracula_problem()
    family = _green_pink(family)
    family["diffSearch"]["addedChroma"] = [0.35, 0.36]
    problem = tf.Problem(family, spec["thresholds"])
    with pytest.raises(ValueError, match="no added band in addedChroma"):
        tf.family_diff(problem, spec["codeRoles"], spec["foreground"])


def test_anchored_diff_refuses_a_chroma_range():
    family, spec, _ = _dracula_problem()
    family = _green_pink(family)
    family["diffSearch"].update(objective="anchored", addedChroma=[0.015, 0.025])
    problem = tf.Problem(family, spec["thresholds"])
    with pytest.raises(ValueError, match="needs the salient diff objective"):
        tf.family_diff(problem, spec["codeRoles"], spec["foreground"])


def test_anchored_diff_searches_the_added_side_in_the_added_band(monkeypatch):
    family, spec, _ = _dracula_problem()
    family = json.loads(json.dumps(family))
    rule = family["diffSearch"]
    del rule["removedFixed"]
    problem = tf.Problem(family, spec["thresholds"])
    bands = {}
    grid = tf._diff_grid

    def spy(problem, role_y, fg_y, lightness, hue_deg, band, min_chroma):
        bands.setdefault(round(hue_deg % 360, 1), set()).add(band)
        return grid(problem, role_y, fg_y, lightness, hue_deg, band, min_chroma)

    monkeypatch.setattr(tf, "_diff_grid", spy)
    tf.search_anchored_diff(problem, spec["codeRoles"], spec["foreground"])
    # The added anchor searches addedBand; the removed anchor keeps hueBand.
    assert bands.pop(rule["addedHue"]) == {rule["addedBand"]}
    assert set().union(*bands.values()) == {rule["hueBand"]}


def test_diff_anchors_reach_with_the_added_band():
    family, spec, _ = _dracula_problem()
    problem = tf.Problem(family, spec["thresholds"])
    # Ultramarine 265 and Dracula pink sit 81.8 degrees apart: bands of 45 and
    # 7.5 reach 52.5 and stay disjoint; 45 and 40 reach 85 and overlap.
    assert tf._diff_anchors(problem, 45.0, 7.5)[0] == pytest.approx(265.0)
    with pytest.raises(ValueError, match="bands reach 85"):
        tf._diff_anchors(problem, 45.0, 40.0)


def test_pinned_removed_diff_refuses_an_empty_added_side(monkeypatch):
    family, spec, _ = _dracula_problem()
    problem = tf.Problem(family, spec["thresholds"])
    models = problem.models.apply(np.zeros((1, 3))).shape[0]
    none = (np.zeros((0, 3)), np.zeros((models, 0, 3)), np.zeros(0), np.zeros(0))
    monkeypatch.setattr(tf, "_salient_side", lambda *a: none)
    with pytest.raises(ValueError, match="no added band meets the floors"):
        tf.search_salient_diff(problem, spec["codeRoles"], spec["foreground"])


def test_diff_grid_widens_its_contrast_margin_with_the_build_boost():
    family, spec, _ = _dracula_problem()
    role_y = {
        n: tp.relative_luminance(r["color"]) for n, r in spec["codeRoles"].items()
    }
    fg_y = tp.relative_luminance(spec["foreground"])
    hue = math.degrees(tf.anchor(family)[family["diff"]["removed"]][2])

    def count(boost: float) -> int:
        problem = tf.Problem(family, spec["thresholds"], boost=boost)
        return sum(
            len(tf._diff_grid(problem, role_y, fg_y, lightness, hue, 30.0))
            for lightness in np.arange(0.2, 0.36, 0.02)
        )

    # A retry at a wider margin must narrow the diff candidates too.
    assert count(4.0) < count(1.0)


def test_diff_refuses_a_family_whose_thresholds_differ_from_the_spec(tmp_path):
    _, spec, _ = _dracula_problem()
    family = json.loads(
        (ROOT / "tokens" / "upstream" / "dracula.json").read_text(encoding="utf-8")
    )
    family["thresholds"] = dict(family.get("thresholds", {}), minAchromatDistance=0.06)
    spec_path, family_path, out = (tmp_path / n for n in ("s.json", "f.json", "o.json"))
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    family_path.write_text(json.dumps(family), encoding="utf-8")
    args = ["--family", str(family_path), "--spec", str(spec_path), "--out", str(out)]
    with pytest.raises(SystemExit, match="minAchromatDistance"):
        tf.main(["diff", *args])
    assert not out.exists()


def test_sweep_measures_text_contrast_against_the_spec_background(monkeypatch):
    import terminal_palette_sweep as sweep

    _, spec, _ = _dracula_problem()
    every_model = sweep.models
    monkeypatch.setattr(sweep, "models", lambda: every_model()[:1])
    black = next(r for r in sweep.sweep(spec) if "lowTextContrast" in r)
    gray = dict(spec, background="#3a3a3a")
    lifted = next(r for r in sweep.sweep(gray) if "lowTextContrast" in r)
    assert lifted["lowTextContrast"][1] < black["lowTextContrast"][1] - 1


def test_family_build_tolerance_decides_acceptance(monkeypatch):
    family, spec, _ = _dracula_problem()

    class Accepted(Exception):
        pass

    def project(self, seed, iters):
        return np.zeros((len(family["roles"]), 3)), 0.0, -0.005

    def accepted(*args, **kwargs):
        raise Accepted

    monkeypatch.setattr(tf.Problem, "project", project)
    monkeypatch.setattr(tf, "glare_capped", accepted)
    with pytest.raises(ValueError, match="no start met"):
        tf.build_at(family, spec, [0], 1, None, "#000000", 1.0)
    with pytest.raises(Accepted):
        tf.build_at(
            dict(family, buildTolerance=0.01), spec, [0], 1, None, "#000000", 1.0
        )


def test_hue_spread_hybrid_takes_the_widest_least_hue_gap():
    upstream = ROOT / "tokens" / "upstream"
    hybrid = json.loads((upstream / "hybrid-huespread.json").read_text("utf-8"))
    sources = [
        json.loads((upstream / f"{n}.json").read_text("utf-8"))
        for n in ("dracula", "catppuccin")
    ]
    chromatic = ("keyword", "type", "function", "string", "number", "constant")
    choices = []
    for role in chromatic:
        options = {}
        for family in sources:
            targets = tf.anchor(family)
            lch = targets[family["roles"][role]["color"]]
            hexed = tf.to_hex(tf.clamp_chroma(np.array([lch]))[0])
            options[hexed] = math.degrees(lch[2]) % 360
        choices.append(options)

    def least_gap(hues):
        ring = sorted(hues)
        return min(
            (b - a) % 360 for a, b in zip(ring, ring[1:] + ring[:1], strict=True)
        )

    colors = hybrid["flavors"]["Hybrid"]["colors"]
    picked = [choices[i][colors[r]] for i, r in enumerate(chromatic)]
    hues = [list(c.values()) for c in choices]
    best = max(least_gap(list(c)) for c in itertools.product(*hues))
    assert least_gap(picked) == pytest.approx(best)
    assert least_gap(picked) == pytest.approx(43.57, abs=0.01)


def test_hue_spread_hybrid_diff_is_a_grayed_green_against_plum():
    import terminal_palette_search as tps

    upstream = ROOT / "tokens" / "upstream"
    family = json.loads((upstream / "hybrid-huespread.json").read_text("utf-8"))
    # The code roles of the build on #1c1c1e; the spec itself stays untracked.
    roles = {
        name: {"color": color}
        for name, color in {
            "keyword": "#ba9bbf",
            "type": "#61cefd",
            "function": "#879fff",
            "string": "#a5e391",
            "number": "#d3c500",
            "constant": "#ed9770",
            "comment": "#7784b7",
            "plain": "#f9dddc",
        }.items()
    }
    thresholds = {**tp.load_spec()["thresholds"], **family["thresholds"]}
    problem = tf.Problem(family, thresholds, background="#1c1c1e")
    diff = tf.family_diff(problem, roles, roles["plain"]["color"])

    def seen(color: str) -> np.ndarray:
        view = problem.models.apply(np.array([tp.linear_rgb(color)]))
        return tps.to_oklab(view.reshape(-1, 3))

    def distance(first: str, second: str) -> float:
        return float(np.linalg.norm(seen(first) - seen(second), axis=1).min())

    pink = math.degrees(tf.anchor(family)["removed"][2])
    salience = {key: distance(color, "#1c1c1e") for key, color in diff.items()}
    for added, removed in tf.DIFF_LIGHTNESS:
        _, chroma, _ = tps.linear_to_lch(np.array([tp.linear_rgb(diff[added])]))[0]
        assert 0.011 <= chroma <= 0.029, (added, diff[added])
        _, _, hue = tps.linear_to_lch(np.array([tp.linear_rgb(diff[removed])]))[0]
        gap = abs((math.degrees(hue) - pink + 180) % 360 - 180)
        assert gap <= family["diffSearch"]["hueBand"] + 1, (removed, diff[removed])
        assert distance(diff[added], diff[removed]) >= thresholds["minCvdDistance"]
    for side in ("Added", "Removed"):
        # Rounding to hex may take a few thousandths off the 0.015 step.
        word, line = salience[f"diff{side}Word"], salience[f"diff{side}"]
        assert word - line >= 0.01, side
        assert line - salience[f"diff{side}Dimmed"] >= 0.01, side
    assert diff == {
        "diffAdded": "#263025",
        "diffRemoved": "#67165c",
        "diffAddedDimmed": "#212c21",
        "diffRemovedDimmed": "#670f54",
        "diffAddedWord": "#2b362a",
        "diffRemovedWord": "#651367",
    }
