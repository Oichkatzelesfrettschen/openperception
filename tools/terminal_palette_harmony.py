#!/usr/bin/env python3
"""
Harmony and legibility figures of a terminal palette spec on its background.

WHY: Evenness of the colors against one background is the part of "pop and
     harmony" that a table can carry; the owner judges beauty from previews.
WHAT: For each spec: the background's Oklab lightness; the lowest WCAG contrast
     of any code role against the background; for the six chromatic code roles
     the standard deviation of Oklab lightness and of chroma (lower is more
     even), the smallest gap between neighbouring hues on the circle in degrees
     and that gap as a fraction of an even split (1.0 is evenly spaced); and
     for each diff background its signed Oklab lightness step from the terminal
     background and its WCAG contrast against it; and for each diff level the
     Ou and Luo two-color harmony CH of its added and removed pair (JSON
     output only). Every figure derives from the emitted hex values.
HOW: python3 tools/terminal_palette_harmony.py --spec a.json b.json [--markdown]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parent))

import terminal_palette as tp
import terminal_palette_search as tps
from validators.cvd import srgb_float_to_cielab


CHROMATIC_ROLES = ("keyword", "type", "function", "string", "number", "constant")
DIFF_LEVELS = {
    "line": ("diffAdded", "diffRemoved"),
    "dimmed": ("diffAddedDimmed", "diffRemovedDimmed"),
    "word": ("diffAddedWord", "diffRemovedWord"),
}


def lch(color: str) -> np.ndarray:
    return tps.linear_to_lch(np.array([tp.linear_rgb(color)]))[0]


def hue_gaps(hues: np.ndarray) -> np.ndarray:
    """Gaps in degrees between neighbouring hues around the circle."""
    ordered = np.sort(np.mod(np.degrees(hues), 360))
    return np.diff(np.append(ordered, ordered[0] + 360))


def ou_luo_lch(
    first: tuple[float, float, float], second: tuple[float, float, float]
) -> float:
    """Two-color harmony CH of Ou and Luo (2006), doi:10.1002/col.20208,
    Eqs. (3) to (9), from CIELAB lightness, chroma and hue in degrees.

    The model was fitted on 10-degree patches against an L* 50 gray, with
    stimuli from L* 34 to 80; a diff band near L* 10 on black lies outside
    that range, so CH there extrapolates. Higher CH is more harmonious."""
    (l1, c1, h1), (l2, c2, h2) = first, second
    hue_step = math.radians((h1 - h2 + 180) % 360 - 180)
    delta_h = 2 * math.sqrt(c1 * c2) * math.sin(hue_step / 2)
    chromatic = math.hypot(delta_h, (c1 - c2) / 1.46)
    h_c = 0.04 + 0.53 * math.tanh(0.8 - 0.045 * chromatic)
    h_l = (
        0.28
        + 0.54 * math.tanh(-3.88 + 0.029 * (l1 + l2))
        + 0.14
        + 0.15 * math.tanh(-2 + 0.2 * abs(l1 - l2))
    )

    def hue_effect(lightness: float, chroma: float, hue: float) -> float:
        e_c = 0.5 + 0.5 * math.tanh(-2 + 0.5 * chroma)
        h_s = (
            -0.08
            - 0.14 * math.sin(math.radians(hue + 50))
            - 0.07 * math.sin(math.radians(2 * hue + 90))
        )
        rise = (90 - hue) / 10
        e_y = (0.22 * lightness - 12.8) / 10 * math.exp(rise - math.exp(rise))
        return e_c * (h_s + e_y)

    return h_c + h_l + hue_effect(l1, c1, h1) + hue_effect(l2, c2, h2)


def cielab_lch(color: str) -> tuple[float, float, float]:
    lightness, a, b = srgb_float_to_cielab(tp.hex_to_srgb(color))
    return lightness, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def ou_luo(first: str, second: str) -> float:
    return ou_luo_lch(cielab_lch(first), cielab_lch(second))


def figures(spec: dict) -> dict:
    background = spec["background"]
    roles = spec["codeRoles"]
    bg_l = float(lch(background)[0])
    contrast = {n: tp.contrast_ratio(r["color"], background) for n, r in roles.items()}
    chromatic = np.array([lch(roles[n]["color"]) for n in CHROMATIC_ROLES])
    gaps = hue_gaps(chromatic[:, 2])
    even = 360 / len(CHROMATIC_ROLES)
    diff = {
        key: {
            "step": round(float(lch(color)[0]) - bg_l, 4),
            "contrast": round(tp.contrast_ratio(color, background), 3),
        }
        for key, color in spec["diff"].items()
    }
    return {
        "name": spec["name"],
        "background": background,
        "backgroundLightness": round(bg_l, 4),
        "minRoleContrast": round(min(contrast.values()), 2),
        "minRole": min(contrast, key=contrast.get),
        "lightnessSpread": round(float(chromatic[:, 0].std()), 4),
        "chromaSpread": round(float(chromatic[:, 1].std()), 4),
        "hueMinGapDegrees": round(float(gaps.min()), 1),
        "hueEvenness": round(float(gaps.min() / even), 3),
        "diff": diff,
        "diffHarmony": {
            level: round(ou_luo(spec["diff"][a], spec["diff"][r]), 3)
            for level, (a, r) in DIFF_LEVELS.items()
        },
    }


def markdown(rows: list[dict]) -> str:
    head = (
        "| spec | background | min role contrast | L spread | C spread | "
        "hue min gap | evenness | min \\|diff step\\| | min diff contrast |\n"
        "|---|---|---|---|---|---|---|---|---|"
    )
    lines = [head]
    for r in rows:
        steps = [abs(d["step"]) for d in r["diff"].values()]
        contrasts = [d["contrast"] for d in r["diff"].values()]
        lines.append(
            f"| {r['name']} | {r['background']} (L {r['backgroundLightness']}) "
            f"| {r['minRoleContrast']} ({r['minRole']}) | {r['lightnessSpread']} "
            f"| {r['chromaSpread']} | {r['hueMinGapDegrees']} | {r['hueEvenness']} "
            f"| {min(steps):.3f} | {min(contrasts):.2f} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--spec", type=Path, nargs="+", required=True)
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args(argv)
    rows = [figures(tp.load_spec(p)) for p in args.spec]
    if args.markdown:
        sys.stdout.write(markdown(rows))
    else:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
