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
     background and its WCAG contrast against it. Every figure derives from the
     emitted hex values.
HOW: python3 tools/terminal_palette_harmony.py --spec a.json b.json [--markdown]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parent))

import terminal_palette as tp
import terminal_palette_search as tps


CHROMATIC_ROLES = ("keyword", "type", "function", "string", "number", "constant")


def lch(color: str) -> np.ndarray:
    return tps.linear_to_lch(np.array([tp.linear_rgb(color)]))[0]


def hue_gaps(hues: np.ndarray) -> np.ndarray:
    """Gaps in degrees between neighbouring hues around the circle."""
    ordered = np.sort(np.mod(np.degrees(hues), 360))
    return np.diff(np.append(ordered, ordered[0] + 360))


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
