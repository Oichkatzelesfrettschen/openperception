#!/usr/bin/env python3
"""Recompute worst code-role separations with colour-science, independently.

For each palette spec and each Machado 2009 deficiency at full severity, the
script simulates the code-role colors with colour-science's own matrices and
Oklab conversion, then reports the worst pair in Oklab and in CAM16-UCS
(average surround, adapting luminance 64/pi * 0.2 cd/m^2, background 20).
It imports nothing from the repository's simulation path, so agreement with
"terminal_palette.py check" is a check on that implementation. No random
draw enters.

Usage:
  python3 tools/terminal_palette_crosscheck.py tokens/terminal-dracula-daltonized.json
"""

from __future__ import annotations

import argparse
import itertools
import json
import warnings
from pathlib import Path

import colour
import numpy as np


DEFICIENCIES = ("Protanomaly", "Deuteranomaly", "Tritanomaly")
WHITE = colour.xy_to_XYZ([0.3127, 0.3290]) * 100
ADAPTING_LUMINANCE = 64 / np.pi * 0.2
BACKGROUND = 20


def worst_pair(points: np.ndarray, names: list[str]) -> tuple[float, str]:
    return min(
        (float(np.linalg.norm(points[i] - points[j])), f"{names[i]}~{names[j]}")
        for i, j in itertools.combinations(range(len(names)), 2)
    )


def crosscheck(spec: dict) -> dict:
    names = list(spec["codeRoles"])
    rgb = np.array(
        [
            [int(r["color"][i : i + 2], 16) / 255 for i in (1, 3, 5)]
            for r in spec["codeRoles"].values()
        ]
    )
    linear = colour.cctf_decoding(rgb, function="sRGB")
    out = {}
    for deficiency in DEFICIENCIES:
        # Machado 2009 builds tritanomaly from a shifted S-cone curve over a
        # wider shift domain; colour-science warns on every call, and the
        # repository's tritan simulation shares the approximation.
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=".*tritanomaly",
                category=colour.utilities.ColourUsageWarning,
            )
            matrix = colour.matrix_cvd_Machado2009(deficiency, 1.0)
        simulated = np.clip(linear @ matrix.T, 0, 1)
        xyz = colour.RGB_to_XYZ(simulated, "sRGB", apply_cctf_decoding=False)
        oklab = colour.XYZ_to_Oklab(xyz)
        cam = colour.XYZ_to_CAM16(xyz * 100, WHITE, ADAPTING_LUMINANCE, BACKGROUND)
        ucs = colour.JMh_CAM16_to_CAM16UCS(np.stack([cam.J, cam.M, cam.h], -1))
        ok_gap, ok_pair = worst_pair(oklab, names)
        ucs_gap, ucs_pair = worst_pair(ucs, names)
        out[deficiency] = {
            "oklab": [round(ok_gap, 4), ok_pair],
            "cam16ucs": [round(ucs_gap, 2), ucs_pair],
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("spec", type=Path, nargs="+")
    args = parser.parse_args(argv)
    result = {"colour-science": colour.__version__}
    for path in args.spec:
        spec = json.loads(path.read_text(encoding="utf-8"))
        result[spec["name"]] = crosscheck(spec)
    print(json.dumps(result, indent=1, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
