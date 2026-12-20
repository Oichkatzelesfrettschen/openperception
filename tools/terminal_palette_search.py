"""Exploratory search for terminal palettes that hold across color-vision models.

The roles search is a seeded hill climb in OKLCH over the eight code roles and
ANSI blue. It maximizes the worst Oklab separation of the palette groups over
normal vision, Machado 2009 at severities 0.1 to 1.0, Viénot 1999 protan and
deutan, and Brettel 1997 at severities 0.5 and 1.0. The penalties enforce the
spec's contrast floors on black, both unsimulated and under every dichromat
model, the glare cap, a neutral plain color and 4.5:1 for ANSI blue. The diff
search grids hue pairs at fixed lightness levels for added and removed
backgrounds that keep every code role readable.

Its output is a candidate. tools/terminal_palette.py check decides whether a
spec built from it passes.

Usage:
    python3 tools/terminal_palette_search.py roles --seed 11 --iters 120000
    python3 tools/terminal_palette_search.py diff --roles ROLES_JSON
"""

from __future__ import annotations

import argparse
import contextlib
import io
import itertools
import json
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

import terminal_palette as tp


sys.path.insert(0, str(tp.ROOT / "algorithms" / "DaltonLens-Python"))

import numpy as np

from daltonlens import simulate


LMS_FROM_LINEAR = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
LAB_FROM_LMS = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]
)
LUMA = np.array([0.2126, 0.7152, 0.0722])
NAMES = (
    "keyword",
    "type",
    "function",
    "string",
    "number",
    "constant",
    "comment",
    "plain",
    "blue",
)
INDEX = {name: i for i, name in enumerate(NAMES)}
GROUPS = (
    tuple(INDEX[n] for n in NAMES[:8]),
    tuple(
        INDEX[n]
        for n in (
            "keyword",
            "type",
            "constant",
            "string",
            "function",
            "comment",
            "plain",
        )
    ),
    tuple(
        INDEX[n] for n in ("string", "constant", "function", "blue", "number", "type")
    ),
)
PAIRS = np.array(
    sorted({tuple(sorted(p)) for g in GROUPS for p in itertools.combinations(g, 2)})
)


class Models:
    def __init__(self) -> None:
        d = simulate.Deficiency
        linear = [np.eye(3)]
        for deficiency in (d.PROTAN, d.DEUTAN, d.TRITAN):
            linear += [
                simulate.machado_2009_matrices[deficiency][k] for k in range(1, 11)
            ]
        vienot = simulate.Simulator_Vienot1999()
        for deficiency in (d.PROTAN, d.DEUTAN):
            probe = np.eye(3, dtype=np.float32).reshape(1, 3, 3)
            linear.append(
                vienot._simulate_dichromacy_linear_rgb(probe, deficiency)[0].T
            )
        self.linear = np.stack(linear)
        brettel = simulate.Simulator_Brettel1997()
        brettel.dumpPrecomputedValues = True
        self.brettel = []
        for deficiency in (d.PROTAN, d.DEUTAN, d.TRITAN):
            with contextlib.redirect_stdout(io.StringIO()):
                brettel._simulate_dichromacy_linear_rgb(
                    np.zeros((1, 1, 3), dtype=np.float32), deficiency
                )
            for severity in (0.5, 1.0):
                self.brettel.append(
                    (
                        brettel.T1.copy(),
                        brettel.T2.copy(),
                        brettel.n_sep_plane_rgb.copy(),
                        severity,
                    )
                )
        self.dichromat = slice(1, None)

    def apply(self, lin: np.ndarray) -> np.ndarray:
        out = [np.einsum("kij,nj->kni", self.linear, lin)]
        for t1, t2, normal, severity in self.brettel:
            projected = np.where((lin @ normal)[:, None] >= 0, lin @ t1.T, lin @ t2.T)
            out.append((severity * projected + (1 - severity) * lin)[None])
        return np.clip(np.concatenate(out), 0.0, 1.0)


def to_oklab(lin: np.ndarray) -> np.ndarray:
    return np.cbrt(lin @ LMS_FROM_LINEAR.T) @ LAB_FROM_LMS.T


def lch_to_linear(lch: np.ndarray) -> np.ndarray:
    lab = np.stack(
        [lch[:, 0], lch[:, 1] * np.cos(lch[:, 2]), lch[:, 1] * np.sin(lch[:, 2])], 1
    )
    return (lab @ np.linalg.inv(LAB_FROM_LMS).T) ** 3 @ np.linalg.inv(LMS_FROM_LINEAR).T


def linear_to_lch(lin: np.ndarray) -> np.ndarray:
    lab = to_oklab(lin)
    return np.stack(
        [lab[:, 0], np.hypot(lab[:, 1], lab[:, 2]), np.arctan2(lab[:, 2], lab[:, 1])], 1
    )


def to_hex(lin: np.ndarray) -> list[str]:
    srgb = np.where(
        lin <= 0.0031308, 12.92 * lin, 1.055 * np.clip(lin, 0, 1) ** (1 / 2.4) - 0.055
    )
    return ["#" + "".join(f"{round(float(v) * 255):02x}" for v in row) for row in srgb]


def contrast(y: np.ndarray, background: float = 0.0) -> np.ndarray:
    return (np.maximum(y, background) + 0.05) / (np.minimum(y, background) + 0.05)


def score(lin: np.ndarray, models: Models, spec: dict) -> tuple[float, float]:
    t = spec["thresholds"]
    simulated = models.apply(lin)
    lab = to_oklab(simulated.reshape(-1, 3)).reshape(simulated.shape)
    separation = float(
        np.linalg.norm(lab[:, PAIRS[:, 0]] - lab[:, PAIRS[:, 1]], axis=2).min()
    )
    text = np.array([INDEX[n] for n in NAMES[:8] if n not in spec.get("dimRoles", [])])
    dim = np.array([INDEX[n] for n in spec.get("dimRoles", [])])
    normal = contrast(lin @ LUMA)
    seen = contrast(simulated[models.dichromat] @ LUMA)
    margin = 1.01
    penalty = float(
        np.clip(t["minTextContrast"] * margin - seen[:, text], 0, None).max()
    )
    penalty += float(
        np.clip(t["minDimContrast"] * margin - seen[:, dim], 0, None).max()
    )
    penalty += float(np.clip(t["minTextContrast"] - normal[text], 0, None).sum())
    penalty += float(np.clip(t["minDimContrast"] * margin - normal[dim], 0, None).sum())
    penalty += float(np.clip(normal - t["maxContrast"], 0, None).sum())
    penalty += max(0.0, t["minDimContrast"] - float(normal[INDEX["blue"]]))
    lch = linear_to_lch(lin)
    penalty += 10 * float(np.clip(lch[:, 0] - 0.92, 0, None).sum())
    penalty += 10 * max(0.0, float(lch[INDEX["plain"], 1]) - 0.02)
    penalty += 10 * max(0.0, 0.05 - float(lch[INDEX["number"], 1]))
    return separation - penalty, separation


def search_roles(spec: dict, seed: int, iters: int, step: float) -> dict:
    models = Models()
    rng = np.random.default_rng(seed)
    start = [spec["codeRoles"][n]["color"] for n in NAMES[:8]] + [spec["ansi"][4]]
    lin = np.array([tp.linear_rgb(c) for c in start])
    best = score(lin, models, spec)
    lch = linear_to_lch(lin)
    for it in range(iters):
        size = step * (1 - it / iters) + 0.004
        trial = lch.copy()
        k = rng.integers(len(NAMES))
        trial[k] += rng.normal(0, [size, size * 0.6, size * 3])
        trial[k, 1] = max(trial[k, 1], 0.0)
        candidate = lch_to_linear(trial)
        if (candidate < -1e-6).any() or (candidate > 1 + 1e-6).any():
            continue
        candidate = np.clip(candidate, 0, 1)
        result = score(candidate, models, spec)
        if result[0] >= best[0]:
            best, lin, lch = result, candidate, trial
    return {
        "separation": round(best[1], 4),
        "penalty": round(best[1] - best[0], 4),
        "roles": dict(zip(NAMES, to_hex(lin), strict=True)),
    }


def max_chroma(lightness: float, hue: float) -> float:
    lo, hi = 0.0, 0.4
    for _ in range(30):
        mid = (lo + hi) / 2
        lin = lch_to_linear(np.array([[lightness, mid, hue]]))[0]
        if (lin >= -1e-9).all() and (lin <= 1 + 1e-9).all():
            lo = mid
        else:
            hi = mid
    return lo


def search_diff(spec: dict, roles: dict[str, str], levels: dict[str, float]) -> dict:
    models = Models()
    t = spec["thresholds"]
    dim = set(spec.get("dimRoles", []))
    role_y = {n: tp.relative_luminance(c) for n, c in roles.items() if n != "blue"}
    out = {}
    for level, lightness in levels.items():
        options = []
        for hue in np.radians(np.arange(0, 360, 5)):
            lin = np.clip(
                lch_to_linear(
                    np.array([[lightness, 0.9 * max_chroma(lightness, hue), hue]])
                )[0],
                0,
                1,
            )
            y = float(lin @ LUMA)
            if all(
                contrast(np.array(ry), y)
                >= (t["minDiffDimContrast"] if n in dim else t["minDiffTextContrast"])
                for n, ry in role_y.items()
            ):
                options.append((float(np.degrees(hue)), lin))
        best = None
        for (hue_a, lin_a), (hue_b, lin_b) in itertools.combinations(options, 2):
            simulated = models.apply(np.stack([lin_a, lin_b]))
            lab = to_oklab(simulated.reshape(-1, 3)).reshape(simulated.shape)
            separation = float(np.linalg.norm(lab[:, 0] - lab[:, 1], axis=1).min())
            if best is None or separation > best[0]:
                best = (separation, hue_a, hue_b, to_hex(np.stack([lin_a, lin_b])))
        if best is not None:
            out[level] = {
                "separation": round(best[0], 4),
                "hues": [best[1], best[2]],
                "colors": best[3],
            }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", type=Path, default=tp.SPEC_PATH)
    sub = parser.add_subparsers(dest="command", required=True)
    roles = sub.add_parser("roles")
    roles.add_argument("--seed", type=int, default=11)
    roles.add_argument("--iters", type=int, default=120000)
    roles.add_argument("--step", type=float, default=0.04)
    diff = sub.add_parser("diff")
    diff.add_argument("--roles", required=True, help="JSON object of role colors")
    args = parser.parse_args(argv)
    spec = tp.load_spec(args.spec)
    if args.command == "roles":
        print(json.dumps(search_roles(spec, args.seed, args.iters, args.step)))
    else:
        levels = {"word": 0.31, "line": 0.27, "dimmed": 0.22}
        print(json.dumps(search_diff(spec, json.loads(args.roles), levels)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
