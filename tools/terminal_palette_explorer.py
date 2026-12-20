#!/usr/bin/env python3
"""
First-principles view of terminal palettes across observers.

WHY: Each observer keeps a different part of a color: normal vision keeps
     lightness and two opponent axes; a protan or deutan dichromat keeps
     lightness and a blue-yellow axis; a tritan keeps lightness and a
     red-teal axis; an achromat keeps lightness alone. A palette that stays
     apart for every observer separates its colors along directions that all
     of these views keep.
WHAT: `axes` finds, at a color, the unit Oklab direction whose worst-observer
     gain (the length of the simulated Oklab change per unit of normal Oklab
     change) is largest, then the best direction orthogonal to it; the gains
     say how much of a lightness or chroma difference survives for the
     reader who loses most. `survival` sweeps hue at fixed lightness and
     chroma and reports the fraction of chroma each observer keeps. `joint`
     reports, per palette, the pair of code roles nearest under the worst
     observer and which observer it is.
HOW: python3 tools/terminal_palette_explorer.py axes --color "#b0c3c2"
     python3 tools/terminal_palette_explorer.py survival --lightness 0.8 --chroma 0.1
     python3 tools/terminal_palette_explorer.py joint --spec tokens/terminal-dracula-daltonized.json
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parent))

import terminal_palette as tp
import terminal_palette_family as tf
import terminal_palette_search as tps


# Full-severity observers by name; Machado 2009 and Brettel 1997 for each
# deficiency, Viénot 1999 for protan and deutan.
def observers() -> list[tuple[str, callable]]:
    m = tf.Models()
    out = [("normal", lambda lin: lin)]
    # Viénot 1999 tritan is outside that model's scope in DaltonLens; it stays
    # here as an extra observer, which can only lower a worst-case gain.
    names = ["protan", "deutan", "tritan"]
    for k, name in enumerate(names):
        matrix = m.linear[1 + 10 * k + 9]
        out.append((f"machado-{name}", lambda lin, a=matrix: np.clip(lin @ a.T, 0, 1)))
    for k, name in enumerate(("protan", "deutan")):
        matrix = m.linear[31 + k]
        out.append((f"vienot-{name}", lambda lin, a=matrix: np.clip(lin @ a.T, 0, 1)))
    full = [b for b in m.brettel if b[3] == 1.0]
    for (t1, t2, normal, _), name in zip(full, names, strict=True):

        def brettel(lin, t1=t1, t2=t2, normal=normal):
            side = (lin @ normal)[..., None] >= 0
            return np.clip(np.where(side, lin @ t1.T, lin @ t2.T), 0, 1)

        out.append((f"brettel-{name}", brettel))
    out.append(("achromat", lambda lin: np.repeat((lin @ tps.LUMA)[..., None], 3, -1)))
    return out


def oklab_to_linear(lab: np.ndarray) -> np.ndarray:
    lms = np.atleast_2d(lab) @ np.linalg.inv(tps.LAB_FROM_LMS).T
    return lms**3 @ np.linalg.inv(tps.LMS_FROM_LINEAR).T


def jacobians(lab: np.ndarray, eps: float = 1e-4) -> dict[str, np.ndarray]:
    """d(simulated Oklab) / d(normal Oklab) at one color, per observer."""
    out = {}
    for name, sim in observers():
        cols = []
        for i in range(3):
            step = np.zeros(3)
            step[i] = eps
            hi = tps.to_oklab(sim(oklab_to_linear(lab + step)))[0]
            lo = tps.to_oklab(sim(oklab_to_linear(lab - step)))[0]
            cols.append((hi - lo) / (2 * eps))
        out[name] = np.stack(cols, 1)
    return out


def best_axes(lab: np.ndarray, samples: int = 20000, seed: int = 7) -> list[dict]:
    """Max-min gain directions on the unit sphere, then in its orthogonal plane."""
    # The achromat keeps lightness alone, so it ranks the first axis only.
    every = jacobians(lab)
    jac = {k: v for k, v in every.items() if k != "achromat"}
    rng = np.random.default_rng(seed)
    dirs = rng.normal(size=(samples, 3))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    gains = np.stack([np.linalg.norm(dirs @ j.T, axis=1) for j in jac.values()])
    first = dirs[int(np.argmax(gains.min(0)))]
    if first[0] < 0:
        first = -first
    theta = np.linspace(0, math.pi, 3601)
    u = np.cross(first, [0, 0, 1.0] if abs(first[2]) < 0.9 else [0, 1.0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(first, u)
    ring = np.cos(theta)[:, None] * u + np.sin(theta)[:, None] * v
    ring_gain = np.stack([np.linalg.norm(ring @ j.T, axis=1) for j in jac.values()])
    second = ring[int(np.argmax(ring_gain.min(0)))]
    third = np.cross(first, second)
    out = []
    for name, d in (("first", first), ("second", second), ("third", third)):
        g = {o: round(float(np.linalg.norm(j @ d)), 3) for o, j in every.items()}
        worst = min((o for o in g if o != "achromat"), key=g.get)
        out.append(
            {
                "axis": name,
                "direction": [round(float(x), 3) for x in d],
                "lightnessShare": round(float(d[0] ** 2), 3),
                "chromaticHue": round(math.degrees(math.atan2(d[2], d[1])) % 180, 1),
                "worstDichromatObserver": worst,
                "worstGain": g[worst],
                "gains": g,
            }
        )
    return out


def survival(lightness: float, chroma: float) -> list[dict]:
    rows = []
    obs = observers()
    for deg in range(0, 360, 5):
        h = math.radians(deg)
        lab = np.array([lightness, chroma * math.cos(h), chroma * math.sin(h)])
        gray = np.array([lightness, 0.0, 0.0])
        lin, lin0 = oklab_to_linear(lab), oklab_to_linear(gray)
        if (lin < 0).any() or (lin > 1).any():
            continue
        row = {"hue": deg}
        for name, sim in obs:
            d = np.linalg.norm(tps.to_oklab(sim(lin)) - tps.to_oklab(sim(lin0)))
            row[name] = round(float(d) / chroma, 3)
        row["worstDichromat"] = min(
            v for k, v in row.items() if k not in ("hue", "normal", "achromat")
        )
        rows.append(row)
    return rows


def joint(spec: dict) -> dict:
    colors = tp.role_colors(spec)
    names = list(colors)
    lin = np.array([tp.linear_rgb(c) for c in colors.values()])
    worst = (math.inf, "", "")
    per_observer = {}
    for name, sim in observers():
        lab = tps.to_oklab(sim(lin))
        best = min(
            (float(np.linalg.norm(lab[i] - lab[j])), f"{names[i]}~{names[j]}")
            for i, j in itertools.combinations(range(len(names)), 2)
        )
        per_observer[name] = [round(best[0], 4), best[1]]
        if name != "achromat" and best[0] < worst[0]:
            worst = (best[0], best[1], name)
    return {
        "name": spec["name"],
        "worstDichromatPair": [round(worst[0], 4), worst[1], worst[2]],
        "perObserver": per_observer,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("axes")
    a.add_argument("--color", required=True)
    s = sub.add_parser("survival")
    s.add_argument("--lightness", type=float, default=0.8)
    s.add_argument("--chroma", type=float, default=0.1)
    j = sub.add_parser("joint")
    j.add_argument("--spec", type=Path, nargs="+", required=True)
    args = parser.parse_args(argv)
    if args.command == "axes":
        lab = np.array(tp.linear_to_oklab(tp.linear_rgb(args.color)))
        print(json.dumps(best_axes(lab), indent=1))
    elif args.command == "survival":
        print(json.dumps(survival(args.lightness, args.chroma)))
    else:
        print(json.dumps([joint(tp.load_spec(p)) for p in args.spec], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
