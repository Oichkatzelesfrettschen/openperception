"""Multi-model color-vision sweep for the terminal palette.

Runs every color group of a terminal palette spec through Machado 2009 and
Brettel 1997 at severities 0.05 to 1.0, Viénot 1999 at full severity, and the
achromat and blue-cone monochromacy simulators, in float precision through
each simulator's linear-RGB method. Prints the worst Oklab separation per
model and deficiency, and the lowest text-role contrast under simulation.

Needs numpy and the vendored DaltonLens-Python.

Usage:
    python3 tools/terminal_palette_sweep.py [--spec PATH] [--json]
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

import terminal_palette as tp


sys.path.insert(0, str(tp.ROOT / "algorithms" / "DaltonLens-Python"))

import numpy as np

from daltonlens import simulate


SEVERITIES = tuple(round(k / 20, 2) for k in range(1, 21))


def palette_groups(spec: dict) -> dict[str, dict[str, str]]:
    groups = {
        "code-roles": tp.role_colors(spec),
        "claude-ansi-roles": tp.claude_ansi_colors(spec),
        "base-hues": dict(zip(tp.BASE_HUES, spec["ansi"][1:7], strict=True)),
    }
    for added, removed in tp.DIFF_LEVELS:
        groups[f"diff/{added}"] = {
            "added": spec["diff"][added],
            "removed": spec["diff"][removed],
        }
    return groups


def models() -> list[tuple[str, str, float, simulate.Simulator, simulate.Deficiency]]:
    d = simulate.Deficiency
    machado = simulate.Simulator_Machado2009()
    brettel = simulate.Simulator_Brettel1997()
    vienot = simulate.Simulator_Vienot1999()
    out = []
    for deficiency in (d.PROTAN, d.DEUTAN, d.TRITAN):
        name = deficiency.name.lower()
        out += [("machado2009", name, s, machado, deficiency) for s in SEVERITIES]
        out += [("brettel1997", name, s, brettel, deficiency) for s in SEVERITIES]
        # Viénot 1999 models protan and deutan dichromacy; DaltonLens names
        # Brettel 1997 as its tritan model.
        if deficiency != d.TRITAN:
            out.append(("vienot1999", name, 1.0, vienot, deficiency))
    out.append(("achromat", "achromat", 1.0, simulate.Simulator_Achromat(), d.ACHROMAT))
    out.append(("bcm", "bcm", 1.0, simulate.Simulator_BCM(), d.BCM))
    return out


def simulate_linear(sim, colors: list[str], deficiency, severity: float) -> np.ndarray:
    lin = np.array([tp.linear_rgb(c) for c in colors], dtype=np.float32)
    out = sim._simulate_cvd_linear_rgb(lin.reshape(1, -1, 3), deficiency, severity)
    return np.clip(out[0], 0.0, 1.0)


def oklab(lin: np.ndarray) -> np.ndarray:
    return np.array([tp.linear_to_oklab(tuple(float(v) for v in row)) for row in lin])


def sweep(spec: dict) -> list[dict]:
    rows = []
    dim = set(spec.get("dimRoles", []))
    background = spec.get("background", "#000000")
    for model, kind, severity, sim, deficiency in models():
        for group, colors in palette_groups(spec).items():
            names = list(colors)
            simulated = simulate_linear(
                sim, list(colors.values()), deficiency, severity
            )
            lab = oklab(simulated)
            dist, pair = min(
                (float(np.linalg.norm(lab[i] - lab[j])), f"{names[i]}~{names[j]}")
                for i, j in itertools.combinations(range(len(names)), 2)
            )
            row = {
                "model": model,
                "type": kind,
                "severity": severity,
                "group": group,
                "min": round(dist, 4),
                "pair": pair,
            }
            if group == "code-roles":
                luma = np.array([0.2126, 0.7152, 0.0722])
                y = simulated @ luma
                # The terminal background passes through the same simulation.
                bg_y = float(
                    simulate_linear(sim, [background], deficiency, severity)[0] @ luma
                )
                contrast = {
                    n: (max(float(v), bg_y) + 0.05) / (min(float(v), bg_y) + 0.05)
                    for n, v in zip(names, y, strict=True)
                }
                text = {n: c for n, c in contrast.items() if n not in dim}
                low = min(text, key=text.get)
                row["lowTextContrast"] = [low, round(text[low], 2)]
            rows.append(row)
    return rows


def worst(rows: list[dict]) -> list[dict]:
    best: dict[tuple[str, str, str], dict] = {}
    for row in rows:
        key = (row["model"], row["type"], row["group"])
        if key not in best or row["min"] < best[key]["min"]:
            best[key] = row
    return list(best.values())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", type=Path, default=tp.SPEC_PATH)
    parser.add_argument("--json", action="store_true", help="print every row as JSON")
    args = parser.parse_args(argv)
    rows = sweep(tp.load_spec(args.spec))
    if args.json:
        print(json.dumps(rows))
        return 0
    for row in worst(rows):
        print(
            f"{row['model']:<12} {row['type']:<9} {row['group']:<26} "
            f"{row['min']:.4f} at severity {row['severity']:.2f} ({row['pair']})"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
