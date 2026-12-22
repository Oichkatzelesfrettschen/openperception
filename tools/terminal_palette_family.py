#!/usr/bin/env python3
"""
Daltonized OLED terminal palettes anchored to an upstream theme family.

WHY: A theme family such as Dracula or Catppuccin carries its identity in the
     hue and chroma of each syntax role. Maximizing the worst separation pushes
     every color to the sRGB gamut edge, so the port keeps the family's colors
     where they sit and moves each one only as far as the floors require.
WHAT: `anchor` merges the dark flavors of a family file in tokens/upstream/
     into one OKLCH target per named color: mean lightness, mean chroma and
     the chroma-weighted circular mean hue. `build` finds, at the strictest
     identity level where a start converges, the palette nearest that target
     by a weighted squared Oklab distance whose hue term carries four times the
     weight, that meets every floor of tools/terminal_palette.py under the
     Machado 2009, Viénot 1999 and Brettel 1997 models; diff backgrounds take
     the least chroma that keeps added and removed apart under every model,
     inside a hue band around the family's diff anchors with one side darker
     when the family file records a diffSearch rule, or, under its salient
     objective, the pair farthest from the terminal background in every model. `diff` reruns only the
     diff backgrounds and the claudeStatus colors on a committed spec.
     The projection runs scipy.optimize SLSQP from the anchor and from
     perturbed starts; scipy is a development dependency.
HOW: python3 tools/terminal_palette_family.py anchor --family tokens/upstream/dracula.json
     python3 tools/terminal_palette_family.py build --family tokens/upstream/dracula.json \\
         --out tokens/terminal-dracula-daltonized.json
     python3 tools/terminal_palette_family.py diff --family tokens/upstream/dracula.json \\
         --spec tokens/terminal-dracula-daltonized.json --out tokens/terminal-dracula-daltonized.json
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import sys
from pathlib import Path

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parent))

import terminal_palette as tp
import terminal_palette_search as tps


ROLE_NAMES = (
    "keyword",
    "type",
    "function",
    "string",
    "number",
    "constant",
    "comment",
    "plain",
)
# Claude Code paints reply code with these fixed ANSI slots.
CLAUDE_ANSI_ROLES = {
    "keyword": 12,
    "type": 6,
    "number+comment": 2,
    "string": 1,
    "function": 3,
    "decorator": 8,
}
HUE_WEIGHT = 4.0
CHROMA_WEIGHT = 2.0
PLAIN_CHROMA = 0.03
# Identity: an anchor color of this chroma or more keeps its hue within the
# band and at least IDENTITY_CHROMA of its chroma.
CHROMATIC = 0.05
IDENTITY_CHROMA = 0.5
FLOOR_FORMS = ("radial", "chroma")
# Chroma ceilings, strictest first: max(scale times the anchor chroma, anchor
# plus the addend); a pastel family stays as near pastel as the floors allow.
CEILINGS = ((1.5, 0.04), (2.0, 0.06), (2.5, 0.08), (4.0, 0.2))
HUE_BANDS = (10.0, 20.0, 30.0, 45.0)
SEPARATION_MARGIN = 1.03
CONTRAST_MARGIN = 1.01
# Multiples of both margins build tries in turn when hex rounding breaks a floor.
MARGIN_BOOSTS = (1.0, 2.0, 4.0)
PENALTY_WEIGHT = 50.0
LIGHTNESS_CAP = 0.92
# A start is accepted when its worst scaled constraint reaches -tolerance: the
# family's buildTolerance, or BUILD_TOLERANCE. A tolerance of 0.01 spends the
# whole contrast margin, so build also runs check on the emitted spec.
BUILD_TOLERANCE = 1e-6
BRIGHT_LIFT = 0.07
BRIGHT_CHROMA = 0.85
BRETTEL_SEVERITIES = (0.25, 0.5, 0.75, 1.0)
# Oklab lightness of the line, dimmed and word diff backgrounds; at these
# levels the foreground and every syntax role keep their diff contrast floors.
DIFF_LIGHTNESS = {
    ("diffAdded", "diffRemoved"): 0.271,
    ("diffAddedDimmed", "diffRemovedDimmed"): 0.221,
    ("diffAddedWord", "diffRemovedWord"): 0.310,
}
# A diff background sits at least this far from the terminal background in
# Oklab lightness, or the line band disappears into the terminal.
DIFF_MIN_STEP = 0.04
# Each stronger diff level (dimmed, line, word) stands at least this much
# further from the terminal background than the level below it.
DIFF_LEVEL_GAP = 0.015
# The darkest diff background the fallback placement uses.
DIFF_MIN_LEVEL = 0.08
# On each side, salience steps down by at least this Oklab distance from
# word to line to dimmed.
DIFF_SALIENCE_GAP = 0.015
BLACK = "#000000"
DIFF_HUE_COST = 0.02
# Tie-break weight of the anchored diff search: 1e-3 times two hue gaps of at
# most 1 each stays under the 0.0025 chroma step of its grid.
DIFF_TIE_WEIGHT = 1e-3


def hex_lch(color: str) -> np.ndarray:
    return tps.linear_to_lch(np.array([tp.linear_rgb(color)]))[0]


def circular_mean(hues: np.ndarray, weights: np.ndarray) -> float:
    return math.atan2(float(weights @ np.sin(hues)), float(weights @ np.cos(hues)))


def anchor(family: dict) -> dict[str, tuple[float, float, float]]:
    """One OKLCH target per color name, merged over the dark flavors."""
    dark = [f for f in family["flavors"].values() if f["dark"]]
    names = sorted(
        {r["color"] for r in family["roles"].values()}
        | set(family["ansi"].values())
        | set(family["diff"].values())
    )
    cap = family.get("anchorChromaCap")
    out = {}
    for name in names:
        lch = np.array([hex_lch(f["colors"][name]) for f in dark])
        chroma = float(lch[:, 1].mean())
        if cap is not None:
            chroma = min(chroma, cap)
        hue = circular_mean(lch[:, 2], lch[:, 1] + 1e-9)
        out[name] = (float(lch[:, 0].mean()), chroma, hue)
    return out


def clamp_chroma(lch: np.ndarray) -> np.ndarray:
    out = lch.copy()
    for i, (lightness, chroma, hue) in enumerate(out):
        out[i, 1] = min(chroma, tps.max_chroma(float(lightness), float(hue)))
    return out


class Models(tps.Models):
    """terminal_palette_search.Models with Brettel 1997 at four severities."""

    def __init__(self) -> None:
        super().__init__()
        # The parent lists each deficiency's planes once per severity.
        planes = [(t1, t2, n) for t1, t2, n, _ in self.brettel[::2]]
        self.brettel = [
            (t1, t2, n, severity)
            for t1, t2, n in planes
            for severity in BRETTEL_SEVERITIES
        ]


class Problem:
    def __init__(
        self,
        family: dict,
        thresholds: dict,
        band: float = 45.0,
        ceiling: tuple[float, float] = CEILINGS[-1],
        floor: str = "radial",
        background: str = BLACK,
        boost: float = 1.0,
    ) -> None:
        if floor not in FLOOR_FORMS:
            raise ValueError(f"floor form {floor!r} not in {FLOOR_FORMS}")
        self.family = family
        self.background = background.lower()
        # Scales the separation and contrast margins above 1; build raises it
        # when the rounded hex of the best start misses a floor.
        self.sep_margin = 1 + (SEPARATION_MARGIN - 1) * boost
        self.contrast_margin = 1 + (CONTRAST_MARGIN - 1) * boost
        self.floor = floor
        self.band = band
        self.ceiling_rule = ceiling
        self.t = thresholds
        self.targets = anchor(family)
        roles = family["roles"]
        self.vars = sorted(
            {roles[r]["color"] for r in ROLE_NAMES} | set(family["ansi"].values())
        )
        self.index = {n: i for i, n in enumerate(self.vars)}
        self.role_var = np.array([self.index[roles[r]["color"]] for r in ROLE_NAMES])
        self.dim = set(family.get("dimRoles", ["comment"]))
        ansi = {int(k): v for k, v in family["ansi"].items()}
        slot_var = dict(ansi)
        slot_var[12] = roles["keyword"]["color"]
        slot_var[8] = roles["comment"]["color"]
        claude = [self.index[slot_var[s]] for s in CLAUDE_ANSI_ROLES.values()]
        claude.append(self.index[roles["plain"]["color"]])
        groups = (
            list(self.role_var),
            claude,
            [self.index[ansi[s]] for s in range(1, 7)],
        )
        pairs = {tuple(sorted(p)) for g in groups for p in itertools.combinations(g, 2)}
        if any(a == b for a, b in pairs):
            raise ValueError("two separated slots share one color name")
        self.pairs = np.array(sorted(pairs))
        floors = np.full(len(self.vars), thresholds["minDimContrast"])
        for r, v in zip(ROLE_NAMES, self.role_var, strict=True):
            if r not in self.dim:
                floors[v] = max(floors[v], thresholds["minTextContrast"])
        self.contrast_floor = floors
        self.role_floor = np.array(
            [
                thresholds["minDimContrast"]
                if r in self.dim
                else thresholds["minTextContrast"]
                for r in ROLE_NAMES
            ]
        )
        styles = [
            (bool(roles[r].get("bold")), bool(roles[r].get("italic")))
            for r in ROLE_NAMES
        ]
        self.style_pairs = np.array(
            [
                (a, b)
                for a, b in itertools.combinations(range(len(ROLE_NAMES)), 2)
                if styles[a] == styles[b]
            ]
        )
        self.target = np.array([self.targets[n] for n in self.vars])
        identity = family.get("identityWeights", {})
        self.weight = np.array([float(identity.get(n, 1.0)) for n in self.vars])
        # Same-style roles keep the anchor's lightness order, which turns each
        # achromat gap into one smooth one-sided constraint.
        anchor_l = self.target[self.role_var, 0]
        self.style_sign = np.array(
            [1.0 if anchor_l[a] >= anchor_l[b] else -1.0 for a, b in self.style_pairs]
        )
        chromatic = [i for i in range(len(self.vars)) if self.target[i, 1] >= CHROMATIC]
        self.chromatic = np.array(chromatic, dtype=int)
        self.neutral = np.array(
            [i for i in range(len(self.vars)) if self.target[i, 1] < CHROMATIC],
            dtype=int,
        )
        c0 = self.target[self.chromatic, 1]
        self.ceiling = np.maximum(ceiling[0] * c0, c0 + ceiling[1])
        hue = self.target[self.chromatic, 2]
        self.radial = np.stack([np.cos(hue), np.sin(hue)], 1)
        self.tangent = np.stack([-np.sin(hue), np.cos(hue)], 1)
        self.models = Models()
        bg_lin = np.array([tp.linear_rgb(self.background)])
        self.bg_y = float(bg_lin[0] @ tps.LUMA)
        self.bg_lightness = float(tps.to_oklab(bg_lin)[0, 0])
        # Each model sees the background too; a gray background stays near its
        # own luminance and a tinted one shifts by a few percent.
        self.bg_seen = self.models.apply(bg_lin) @ tps.LUMA

    def lch(self, x: np.ndarray) -> np.ndarray:
        lab = x.reshape(-1, 3)
        return np.stack(
            [
                lab[:, 0],
                np.hypot(lab[:, 1], lab[:, 2]),
                np.arctan2(lab[:, 2], lab[:, 1]),
            ],
            1,
        )

    def distance(self, x: np.ndarray) -> float:
        """Weighted sum of squared lightness, chroma and hue differences.

        The specs record this objective as "distance"; it is squared, so its
        square root is the weighted Oklab distance.
        """
        lch = self.lch(x)
        d_l = lch[:, 0] - self.target[:, 0]
        d_c = lch[:, 1] - self.target[:, 1]
        # The hue term scales with the anchor's chroma, so draining a color of
        # chroma does not erase its hue penalty.
        d_h = 2 * self.target[:, 1] * np.sin((lch[:, 2] - self.target[:, 2]) / 2)
        return float(
            (
                self.weight * (d_l**2 + CHROMA_WEIGHT * d_c**2 + HUE_WEIGHT * d_h**2)
            ).sum()
        )

    def constraints(self, x: np.ndarray) -> np.ndarray:
        """Every floor as g(x) >= 0, each block scaled to order one."""
        t = self.t
        lab = x.reshape(-1, 3)
        raw = np.cbrt(np.zeros(1)) + (lab @ np.linalg.inv(tps.LAB_FROM_LMS).T) ** 3
        lin_raw = raw @ np.linalg.inv(tps.LMS_FROM_LINEAR).T
        lin = np.clip(lin_raw, 0, 1)
        sims = self.models.apply(lin)
        oklab = tps.to_oklab(sims.reshape(-1, 3)).reshape(sims.shape)
        sep = np.linalg.norm(
            oklab[:, self.pairs[:, 0]] - oklab[:, self.pairs[:, 1]], axis=2
        )
        blocks = [10 * (sep.ravel() - t["minCvdDistance"] * self.sep_margin)]
        y = lin @ tps.LUMA
        normal = tps.contrast(y, self.bg_y)
        blocks.append(
            (normal - self.contrast_floor * self.contrast_margin) / self.contrast_floor
        )
        blocks.append((t["maxContrast"] - normal) / t["maxContrast"])
        seen = tps.contrast(
            sims[self.models.dichromat][:, self.role_var] @ tps.LUMA,
            self.bg_seen[self.models.dichromat],
        )
        blocks.append(
            ((seen - self.role_floor * self.contrast_margin) / self.role_floor).ravel()
        )
        blocks.append(10 * (LIGHTNESS_CAP - lab[self.role_var, 0]))
        blocks.append(self.identity(x))
        floor = t.get("minAchromatDistance")
        if floor is not None and len(self.style_pairs):
            gray = np.cbrt(np.clip(y[self.role_var], 0, None))
            gap = gray[self.style_pairs[:, 0]] - gray[self.style_pairs[:, 1]]
            blocks.append(10 * (self.style_sign * gap - floor * self.sep_margin))
        blocks.append(10 * lin_raw.ravel())
        blocks.append(10 * (1 - lin_raw.ravel()))
        return np.concatenate(blocks)

    def identity(self, x: np.ndarray) -> np.ndarray:
        """Hue band, chroma floor and ceiling, and neutral caps as g(x) >= 0."""
        lab = x.reshape(-1, 3)
        blocks = []
        ab = lab[self.chromatic, 1:]
        radial = (ab * self.radial).sum(1)
        tangent = (ab * self.tangent).sum(1)
        slope = math.tan(math.radians(self.band))
        # The radial form bounds the chroma along the anchor direction, a
        # linear and stricter stand-in for the full-chroma floor that keeps
        # each SLSQP subproblem convex in this block.
        held = radial if self.floor == "radial" else np.hypot(ab[:, 0], ab[:, 1])
        blocks.append(10 * (held - IDENTITY_CHROMA * self.target[self.chromatic, 1]))
        blocks.append(10 * (radial * slope - tangent))
        blocks.append(10 * (radial * slope + tangent))
        blocks.append(10 * (self.ceiling - np.hypot(ab[:, 0], ab[:, 1])))
        # Near-neutral anchors (plain text, gray comments) stay near neutral.
        neutral = lab[self.neutral, 1:]
        cap = np.maximum(PLAIN_CHROMA, self.target[self.neutral, 1])
        blocks.append(10 * (cap - np.hypot(neutral[:, 0], neutral[:, 1])))
        return np.concatenate(blocks)

    def start(self, rng: np.random.Generator | None) -> np.ndarray:
        lch = self.target.copy()
        lch[self.role_var, 0] = np.minimum(lch[self.role_var, 0], LIGHTNESS_CAP)
        lch = clamp_chroma(lch)
        if rng is not None:
            lch = lch + rng.normal(0, [0.04, 0.02, 0.15], lch.shape)
            lch[:, 0] = np.clip(lch[:, 0], 0.3, LIGHTNESS_CAP)
            lch[:, 1] = np.clip(lch[:, 1], 0, None)
            lch = clamp_chroma(lch)
        return np.stack(
            [lch[:, 0], lch[:, 1] * np.cos(lch[:, 2]), lch[:, 1] * np.sin(lch[:, 2])], 1
        ).ravel()

    def project(self, seed: int, iters: int) -> tuple[np.ndarray, float, float]:
        """Nearest point to the anchor that meets every floor (SLSQP)."""
        from scipy.optimize import minimize

        rng = None if seed == 0 else np.random.default_rng(seed)
        x0 = self.start(rng)
        # Phase one raises the worst constraint through a slack variable, which
        # keeps every linearized subproblem feasible; phase two projects.
        elastic = minimize(
            lambda z: -z[-1] + 0.01 * self.distance(z[:-1]),
            np.append(x0, self.constraints(x0).min()),
            method="SLSQP",
            constraints=[
                {"type": "ineq", "fun": lambda z: self.constraints(z[:-1]) - z[-1]}
            ],
            options={"maxiter": iters, "ftol": 1e-12},
        )
        x = elastic.x[:-1]
        if self.constraints(x).min() >= 0:
            result = minimize(
                self.distance,
                x,
                method="SLSQP",
                constraints=[{"type": "ineq", "fun": self.constraints}],
                options={"maxiter": iters, "ftol": 1e-12},
            )
            if self.constraints(result.x).min() >= -1e-9:
                x = result.x
        worst = float(self.constraints(x).min())
        return self.lch(x), self.distance(x), worst


def glare_capped(
    lch: np.ndarray, max_contrast: float, low: float = 0.0, background: str = BLACK
) -> np.ndarray:
    """The color, darkened toward lightness `low` until its hex meets the
    glare cap that check holds every emitted color to on the background;
    a color under the cap returns unchanged. `low` must lie under the cap,
    since the bisection returns it when no lighter point does."""
    hue = float(lch[2])

    def at(lightness: float) -> np.ndarray:
        return np.array(
            [lightness, min(float(lch[1]), tps.max_chroma(lightness, hue)), hue]
        )

    def glare(color: np.ndarray) -> bool:
        return tp.contrast_ratio(to_hex(color), background) > max_contrast

    if not glare(lch):
        return lch
    high = float(lch[0])
    for _ in range(40):
        middle = (low + high) / 2
        if glare(at(middle)):
            high = middle
        else:
            low = middle
    return at(low)


def bright(
    lch: np.ndarray, max_contrast: float = math.inf, background: str = BLACK
) -> np.ndarray:
    """The bright slot: lighter by BRIGHT_LIFT, chroma scaled by BRIGHT_CHROMA,
    and no lighter than the glare cap allows."""
    lightness = min(float(lch[0]) + BRIGHT_LIFT, LIGHTNESS_CAP)
    hue = float(lch[2])
    chroma = min(float(lch[1]) * BRIGHT_CHROMA, tps.max_chroma(lightness, hue))
    return glare_capped(
        np.array([lightness, chroma, hue]), max_contrast, float(lch[0]), background
    )


def to_hex(lch: np.ndarray) -> str:
    return tps.to_hex(np.clip(tps.lch_to_linear(np.atleast_2d(lch)), 0, 1))[0]


def build_ansi(problem: Problem, lch: np.ndarray) -> list[str]:
    roles = problem.family["roles"]
    ansi = {int(k): v for k, v in problem.family["ansi"].items()}
    of = {n: lch[i] for n, i in problem.index.items()}
    plain = of[roles["plain"]["color"]]
    slots = [problem.background]
    slots += [to_hex(of[ansi[s]]) for s in range(1, 7)]
    slots += [to_hex(plain), to_hex(of[roles["comment"]["color"]])]
    cap = problem.t["maxContrast"]
    slots += [to_hex(bright(of[ansi[s]], cap, problem.background)) for s in range(1, 7)]
    slots.append(to_hex(np.array([LIGHTNESS_CAP, 0.0, 0.0])))
    slots[12] = to_hex(of[roles["keyword"]["color"]])
    return slots


def hue_gap(hue: np.ndarray, target: float) -> np.ndarray:
    """Angular distance to the target hue, as a fraction of a half turn."""
    return np.abs(np.angle(np.exp(1j * (hue - target)))) / math.pi


def warm(hue: np.ndarray) -> np.ndarray:
    """Oklab hues from -60 to 120 degrees: reds, oranges and yellows."""
    return np.mod(np.degrees(hue) + 60, 360) < 180


def clear_of(lightness: float, background: float, step: float = DIFF_MIN_STEP) -> bool:
    return abs(lightness - background) >= step - 1e-9


def single_placements(
    level: float, background: float, step: float = DIFF_MIN_STEP
) -> list[float]:
    """Lightness levels to try for one diff level, best first: the level
    itself when it stands off the terminal background by step, else the
    lighter edge of that clearance; the darker edge of the same clearance
    follows as the fallback when the floors rule the lighter one out, so a
    level placed below the background still clears the level before it."""
    first = level if clear_of(level, background, step) else background + step
    options = [first]
    darker = background - step
    if darker >= DIFF_MIN_LEVEL and darker not in options:
        options.append(darker)
    return options


def pair_placements(
    l_added: float, l_removed: float, background: float, step: float = DIFF_MIN_STEP
) -> list[tuple[float, float]]:
    """Lightness pairs to try for one diff level, best first.

    Lighter placement keeps the pair's order and offset: a side inside the
    clearance band moves out of it, the lighter side up and the darker side
    down, so the offset only grows. Darker placement shifts both sides down
    together until both clear the band; it is the fallback when the floors
    rule the first out. Against a black background both leave the pair as is.
    """
    light, dark = max(l_added, l_removed), min(l_added, l_removed)
    if not clear_of(light, background, step):
        light = background + step
    if not clear_of(dark, background):
        dark = background - DIFF_MIN_STEP
    options = []
    if dark >= DIFF_MIN_LEVEL:
        options.append((light, dark))
    for shift in np.arange(0.0, 0.3, 0.005):
        down = (max(l_added, l_removed) - shift, min(l_added, l_removed) - shift)
        if down[1] < DIFF_MIN_LEVEL:
            break
        if all(clear_of(v, background) for v in down):
            options.append(down)
            break
    placed = []
    for light, dark in options:
        pair = (light, dark) if l_added >= l_removed else (dark, light)
        if pair not in placed:
            placed.append(pair)
    return placed


def search_diff(problem: Problem, roles: dict[str, dict], foreground: str) -> dict:
    """Least-chroma added and removed backgrounds per diff level."""
    t = problem.t
    targets = problem.targets
    hue_added = targets[problem.family["diff"]["added"]][2]
    hue_removed = targets[problem.family["diff"]["removed"]][2]
    role_y = {n: tp.relative_luminance(r["color"]) for n, r in roles.items()}
    fg_y = tp.relative_luminance(foreground)
    models = problem.models
    out = {}
    step = DIFF_MIN_STEP
    for (added, removed), level in sorted(DIFF_LIGHTNESS.items(), key=lambda kv: kv[1]):
        reason = "no background meets the contrast floors"
        for lightness in single_placements(level, problem.bg_lightness, step):
            cands = []
            for hue in np.radians(np.arange(0, 360, 5)):
                top = min(0.9 * tps.max_chroma(lightness, hue), 0.2)
                for chroma in np.arange(0.01, top, 0.005):
                    lin = np.clip(
                        tps.lch_to_linear(np.array([[lightness, chroma, hue]]))[0], 0, 1
                    )
                    y = float(lin @ tps.LUMA)
                    ok = (
                        tps.contrast(np.array(fg_y), y)
                        >= t["minDiffTextContrast"] * problem.contrast_margin
                    )
                    ok = ok and all(
                        tps.contrast(np.array(ry), y)
                        >= problem.contrast_margin
                        * (
                            t["minDiffDimContrast"]
                            if n in problem.dim
                            else t["minDiffTextContrast"]
                        )
                        for n, ry in role_y.items()
                    )
                    if ok:
                        cands.append((float(chroma), float(hue), lin))
            if not cands:
                reason = "no background meets the contrast floors"
                continue
            lins = np.stack([c[2] for c in cands])
            sims = models.apply(lins)
            lab = tps.to_oklab(sims.reshape(-1, 3)).reshape(sims.shape)
            chroma = np.array([c[0] for c in cands])
            hue = np.array([c[1] for c in cands])

            cost_a = chroma + DIFF_HUE_COST * hue_gap(hue, hue_added)
            cost_r = chroma + DIFF_HUE_COST * hue_gap(hue, hue_removed)
            # Each side stays in the warm or cool half of the hue circle that its
            # family anchor occupies, so added and removed never trade places.
            side = warm(hue)
            cost_a[side != warm(np.array([hue_added]))[0]] = np.inf
            cost_r[side != warm(np.array([hue_removed]))[0]] = np.inf
            floor = t["minCvdDistance"] * problem.sep_margin
            best = None
            for a in np.argsort(cost_a):
                if not np.isfinite(cost_a[a]) or (
                    best is not None and cost_a[a] >= best[0]
                ):
                    break
                sep = np.linalg.norm(lab[:, a][:, None] - lab, axis=2).min(axis=0)
                pair_cost = np.maximum(cost_a[a], cost_r)
                pair_cost[sep < floor] = np.inf
                r = int(np.argmin(pair_cost))
                if np.isfinite(pair_cost[r]) and (
                    best is None or pair_cost[r] < best[0]
                ):
                    best = (float(pair_cost[r]), int(a), r, float(sep[r]))
            if best is None:
                reason = "no diff pair meets the floors"
                continue
            _, a, r, sep = best
            out[added] = tps.to_hex(lins[a][None])[0]
            out[removed] = tps.to_hex(lins[r][None])[0]
            step = abs(lightness - problem.bg_lightness) + DIFF_LEVEL_GAP
            break
        else:
            raise ValueError(f"{reason} at {added}")
    return {k: out[k] for pair in DIFF_LIGHTNESS for k in pair}


def _diff_grid(
    problem: Problem,
    role_y: dict[str, float],
    fg_y: float,
    lightness: float,
    hue_deg: float,
    band: float,
    min_chroma: float = 0.005,
) -> list[tuple[float, float, np.ndarray]]:
    """Backgrounds at one lightness within the hue band that keep every floor,
    as (chroma, hue gap to the anchor as a fraction of a half turn, linear RGB)."""
    t = problem.t
    cands = []
    for degrees in np.arange(hue_deg - band, hue_deg + band + 0.1, 2.5):
        hue = math.radians(degrees % 360)
        top = min(0.9 * tps.max_chroma(lightness, hue), 0.2)
        for chroma in np.arange(min_chroma, top, 0.0025):
            lin = np.clip(
                tps.lch_to_linear(np.array([[lightness, chroma, hue]]))[0], 0, 1
            )
            y = float(lin @ tps.LUMA)
            ok = (
                tps.contrast(np.array(fg_y), y)
                >= t["minDiffTextContrast"] * problem.contrast_margin
            )
            ok = ok and all(
                tps.contrast(np.array(ry), y)
                >= problem.contrast_margin
                * (
                    t["minDiffDimContrast"]
                    if n in problem.dim
                    else t["minDiffTextContrast"]
                )
                for n, ry in role_y.items()
            )
            if ok:
                gap = float(hue_gap(np.array(hue), math.radians(hue_deg)))
                cands.append((float(chroma), gap, lin))
    return cands


def search_anchored_diff(
    problem: Problem, roles: dict[str, dict], foreground: str
) -> dict:
    """Least-chroma diff backgrounds inside a hue band around the family's
    added and removed anchors, with one side darker by a recorded offset.

    Red and green anchors fall on one protan and deutan confusion line, so a
    pair inside a narrow band around both separates by lightness alone; the
    offset supplies that lightness and the band keeps the family's hues.
    """
    rule = problem.family["diffSearch"]
    band = float(rule["hueBand"])
    # The least chroma a band may take; least-chroma search on a gray
    # terminal otherwise settles on near-gray bands that separate by
    # lightness alone.
    min_chroma = float(rule.get("minChroma", 0.005))
    dark = rule["darkSide"]
    if dark not in ("added", "removed"):
        raise ValueError(f"darkSide {dark!r} is neither added nor removed")
    added_band = float(rule.get("addedBand", band))
    hue_added, hue_removed = _diff_anchors(problem, band, added_band)
    role_y = {n: tp.relative_luminance(r["color"]) for n, r in roles.items()}
    fg_y = tp.relative_luminance(foreground)
    floor = problem.t["minCvdDistance"] * problem.sep_margin
    out = {}
    step = DIFF_MIN_STEP
    for added, removed in sorted(
        DIFF_LIGHTNESS, key=lambda pair: rule["levels"][pair[0]]["lightness"]
    ):
        level = rule["levels"][added]
        top, offset = float(level["lightness"]), float(level["offset"])
        pair = (top, top - offset) if dark == "removed" else (top - offset, top)
        reason = "no background meets the contrast floors"
        for l_added, l_removed in pair_placements(*pair, problem.bg_lightness, step):
            side_a = _diff_grid(
                problem, role_y, fg_y, l_added, hue_added, added_band, min_chroma
            )
            side_r = _diff_grid(
                problem, role_y, fg_y, l_removed, hue_removed, band, min_chroma
            )
            if not side_a or not side_r:
                reason = "no background meets the contrast floors"
                continue
            lin_a = np.stack([c[2] for c in side_a])
            lin_r = np.stack([c[2] for c in side_r])
            lab_a, lab_r = (
                tps.to_oklab(s.reshape(-1, 3)).reshape(s.shape)
                for s in (problem.models.apply(lin_a), problem.models.apply(lin_r))
            )
            chroma_a = np.array([c[0] for c in side_a])
            chroma_r = np.array([c[0] for c in side_r])
            gap_a = np.array([c[1] for c in side_a])
            gap_r = np.array([c[1] for c in side_r])
            # The larger chroma of the pair decides; among pairs of equal chroma,
            # the one nearer both anchor hues wins. Each hue gap is at most 1, so
            # the tie term stays at or under 0.002, below the 0.0025 chroma step.
            best = None
            for a in np.lexsort((gap_a, chroma_a)):
                if best is not None and chroma_a[a] > best[1]:
                    break
                sep = np.linalg.norm(lab_a[:, a][:, None] - lab_r, axis=2).min(axis=0)
                pair = np.maximum(chroma_a[a], chroma_r)
                key = pair + DIFF_TIE_WEIGHT * (gap_a[a] + gap_r)
                key[sep < floor] = np.inf
                r = int(np.argmin(key))
                if np.isfinite(key[r]) and (best is None or key[r] < best[0]):
                    best = (float(key[r]), float(pair[r]), int(a), r)
            if best is None:
                reason = "no diff pair meets the floors"
                continue
            _, _, a, r = best
            out[added] = tps.to_hex(lin_a[a][None])[0]
            out[removed] = tps.to_hex(lin_r[r][None])[0]
            step = abs(max(l_added, l_removed) - problem.bg_lightness) + DIFF_LEVEL_GAP
            break
        else:
            raise ValueError(f"{reason} at {added}")
    return {k: out[k] for pair in DIFF_LIGHTNESS for k in pair}


def _salient_added(
    problem: Problem,
    fixed: dict[str, str],
    side: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray],
    floor: float,
    text: tuple[dict[str, float], float],
) -> dict:
    """Added bands against removed bands the family pins as hex.

    Each pinned band must keep the text floors, and the pinned salience must
    step down by DIFF_SALIENCE_GAP from word to line to dimmed. Each added
    level keeps the CVD floor from the pinned removed band of its level, and
    the added salience steps down the same way; the search maximizes the
    dimmed, then the line, then the word salience."""
    expected = {removed for _, removed in DIFF_LIGHTNESS}
    if set(fixed) != expected:
        raise ValueError(
            f"removedFixed names {sorted(fixed)}; it must name {sorted(expected)}"
        )
    lin, lab, sal, gap = side
    value = sal - DIFF_TIE_WEIGHT * gap
    step = DIFF_SALIENCE_GAP
    background = tps.to_oklab(
        problem.models.apply(np.array([tp.linear_rgb(problem.background)])).reshape(
            -1, 3
        )
    )
    clear, pin_salience = {}, {}
    for added, removed in DIFF_LIGHTNESS:
        pin_lin = np.array([tp.linear_rgb(fixed[removed])])
        if not _keeps_text_floors(problem, *text, pin_lin @ tps.LUMA)[0]:
            raise ValueError(
                f"pinned {removed} {fixed[removed]} misses the diff contrast floors"
            )
        pinned = tps.to_oklab(problem.models.apply(pin_lin).reshape(-1, 3))
        pin_salience[removed] = float(np.linalg.norm(pinned - background, axis=1).min())
        sep = np.linalg.norm(lab - pinned[:, None, :], axis=2).min(axis=0)
        clear[added] = sep >= floor
    for upper, lower in (
        ("diffRemovedWord", "diffRemoved"),
        ("diffRemoved", "diffRemovedDimmed"),
    ):
        if pin_salience[upper] < pin_salience[lower] + step:
            raise ValueError(
                f"pinned {lower} stands less than {step} below {upper} in salience"
            )
    word = clear["diffAddedWord"]
    top_word = sal[word].max() if word.any() else -np.inf
    line = clear["diffAdded"] & (sal + step <= top_word)
    top_line = sal[line].max() if line.any() else -np.inf
    dimmed = clear["diffAddedDimmed"] & (sal + step <= top_line)
    out = {}
    allowed = np.ones(len(sal), dtype=bool)
    for (added, removed), within in (
        (("diffAddedDimmed", "diffRemovedDimmed"), dimmed),
        (("diffAdded", "diffRemoved"), line),
        (("diffAddedWord", "diffRemovedWord"), word),
    ):
        candidates = np.flatnonzero(allowed & within)
        if not len(candidates):
            raise ValueError(f"no added band meets the floors at {added}")
        p = int(candidates[np.argmax(value[candidates])])
        out[added] = tps.to_hex(lin[p][None])[0]
        out[removed] = fixed[removed].lower()
        allowed = sal >= sal[p] + step
    return {k: out[k] for pair in DIFF_LIGHTNESS for k in pair}


def _diff_anchors(
    problem: Problem, band: float, added_band: float
) -> tuple[float, float]:
    """The added and removed anchor hues in degrees; the added band and the
    removed band must be disjoint."""
    targets = problem.targets
    rule = problem.family.get("diffSearch", {})
    # addedHue, an Oklab hue in degrees, replaces the added code role's hue,
    # so the added band can take a hue no code role carries.
    if "addedHue" in rule:
        hue_added = float(rule["addedHue"]) % 360
    else:
        hue_added = math.degrees(targets[problem.family["diff"]["added"]][2]) % 360
    hue_removed = math.degrees(targets[problem.family["diff"]["removed"]][2]) % 360
    # Disjoint bands keep added and removed from trading places, the role the
    # warm and cool halves play in search_diff.
    apart = abs((hue_added - hue_removed + 180) % 360 - 180)
    reach = band + added_band
    if apart <= reach:
        raise ValueError(
            f"diff hue bands overlap: anchors {apart:.1f} degrees apart, "
            f"bands reach {reach}"
        )
    return hue_added, hue_removed


def _keeps_text_floors(
    problem: Problem, role_y: dict[str, float], fg_y: float, y: np.ndarray
) -> np.ndarray:
    """Which backgrounds of luminance y keep the foreground and every code role
    at their diff contrast floors, with the build's contrast margin."""
    t = problem.t
    ok = tps.contrast(y, fg_y) >= t["minDiffTextContrast"] * problem.contrast_margin
    for name, ry in role_y.items():
        floor = (
            t["minDiffDimContrast"] if name in problem.dim else t["minDiffTextContrast"]
        )
        ok &= tps.contrast(y, ry) >= floor * problem.contrast_margin
    return ok


def _salient_side(
    problem: Problem,
    role_y: dict[str, float],
    fg_y: float,
    hue_deg: float,
    band: float,
    min_chroma: float,
    low: float,
    max_chroma: float = 0.2,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Every background in the hue band from lightness `low` up that keeps the
    text floors, as linear RGB, Oklab per vision model, salience and hue gap.

    Salience is the least Oklab distance from the terminal background over the
    vision models, each model seeing the background too."""
    rows = []
    for lightness in np.arange(low, 0.7, 0.01):
        for degrees in np.arange(hue_deg - band, hue_deg + band + 0.1, 2.5):
            hue = math.radians(degrees % 360)
            top = min(0.9 * tps.max_chroma(lightness, hue), max_chroma)
            gap = float(hue_gap(np.array(hue), math.radians(hue_deg)))
            rows += [
                (lightness, chroma, hue, gap)
                for chroma in np.arange(min_chroma, top, 0.005)
            ]
    grid = np.array(rows).reshape(-1, 4)
    lin = np.clip(tps.lch_to_linear(grid[:, :3]), 0, 1)
    ok = _keeps_text_floors(problem, role_y, fg_y, lin @ tps.LUMA)
    lin, gap = lin[ok], grid[ok, 3]
    sims = problem.models.apply(lin)
    lab = tps.to_oklab(sims.reshape(-1, 3)).reshape(sims.shape)
    bg_lab = tps.to_oklab(
        problem.models.apply(np.array([tp.linear_rgb(problem.background)])).reshape(
            -1, 3
        )
    )
    salience = np.linalg.norm(lab - bg_lab[:, None, :], axis=2).min(axis=0)
    return lin, lab, salience, gap


def _chroma_range(value: object) -> tuple[float, float]:
    """A family's [least, greatest] Oklab chroma, or a ValueError."""
    numbers = isinstance(value, (list, tuple)) and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in value
    )
    if not numbers or len(value) != 2 or not 0 <= value[0] <= value[1] < math.inf:
        raise ValueError(f"addedChroma {value!r} is not a chroma range")
    return float(value[0]), float(value[1])


def _salient_pairs(
    lab_a: np.ndarray, lab_r: np.ndarray, floor: float
) -> tuple[np.ndarray, np.ndarray]:
    """Index pairs (added, removed) whose least Oklab distance over the vision
    models meets the CVD floor, computed in blocks of added rows."""
    rows, cols = [np.empty(0, dtype=int)], [np.empty(0, dtype=int)]
    for s in range(0, lab_a.shape[1], 16):
        sep = np.linalg.norm(
            lab_a[:, s : s + 16, None, :] - lab_r[:, None, :, :], axis=3
        ).min(axis=0)
        i, j = np.nonzero(sep >= floor)
        rows.append(i + s)
        cols.append(j)
    return np.concatenate(rows).astype(int), np.concatenate(cols).astype(int)


def search_salient_diff(
    problem: Problem, roles: dict[str, dict], foreground: str
) -> dict:
    """Diff backgrounds that stand out most from the terminal in every vision
    model while every code role keeps its text contrast on them.

    Each band sits at Oklab lightness max(background + DIFF_MIN_STEP,
    DIFF_MIN_LEVEL), so a band never reads as a hole in a gray terminal. Each
    level is an added and removed pair that keeps the CVD floor between them;
    on each side the line band stands at least DIFF_SALIENCE_GAP less salient
    than the word band, and the dimmed band as much less than the line band.
    The search maximizes the least salient pair over the three levels (the
    dimmed level), then the line level, then the word level. A family that
    records removedFixed keeps those removed bands and searches the added side
    alone, in addedBand around addedHue when it records them. addedChroma, a
    least and greatest Oklab chroma sampled from the least in steps of 0.005,
    replaces minChroma on the added side, so that side can be a gray or a
    grayed hue.
    """
    rule = problem.family["diffSearch"]
    band = float(rule["hueBand"])
    min_chroma = float(rule.get("minChroma", 0.005))
    added_band = float(rule.get("addedBand", band))
    hue_added, hue_removed = _diff_anchors(problem, band, added_band)
    role_y = {n: tp.relative_luminance(r["color"]) for n, r in roles.items()}
    fg_y = tp.relative_luminance(foreground)
    floor = problem.t["minCvdDistance"] * problem.sep_margin
    low = max(problem.bg_lightness + DIFF_MIN_STEP, DIFF_MIN_LEVEL)
    least, greatest = min_chroma, 0.2
    if "addedChroma" in rule:
        least, greatest = _chroma_range(rule["addedChroma"])
        # The grid's stop is exclusive; the offset keeps an on-step greatest
        # chroma in it.
        greatest += 1e-9
    lin_a, lab_a, sal_a, gap_a = _salient_side(
        problem, role_y, fg_y, hue_added, added_band, least, low, greatest
    )
    if "addedChroma" in rule and not len(sal_a):
        raise ValueError(
            f"no added band in addedChroma {rule['addedChroma']} meets the "
            "diff contrast floors inside the sRGB gamut"
        )
    if "removedFixed" in rule:
        return _salient_added(
            problem,
            rule["removedFixed"],
            (lin_a, lab_a, sal_a, gap_a),
            floor,
            (role_y, fg_y),
        )
    lin_r, lab_r, sal_r, gap_r = _salient_side(
        problem, role_y, fg_y, hue_removed, band, min_chroma, low
    )
    pa, pr = _salient_pairs(lab_a, lab_r, floor)
    if not len(pa):
        raise ValueError("no diff pair meets the floors at diffAddedDimmed")
    x, y = sal_a[pa], sal_r[pr]
    value = np.minimum(x, y) - DIFF_TIE_WEIGHT * (gap_a[pa] + gap_r[pr])
    step = DIFF_SALIENCE_GAP

    def stepped_below(within: np.ndarray) -> np.ndarray:
        # A pair qualifies when some pair of `within` is at least `step`
        # more salient on both sides: the prefix maximum of removed salience
        # over pairs sorted by added salience answers it for every pair.
        order = np.argsort(-x[within])
        xs = x[within][order]
        top_r = np.maximum.accumulate(y[within][order])
        k = np.searchsorted(-xs, -(x + step), side="right")
        ok = k > 0
        ok[ok] &= top_r[k[ok] - 1] >= y[ok] + step
        return ok

    every = np.ones(len(x), dtype=bool)
    under_word = stepped_below(every)
    under_line = stepped_below(under_word)
    out = {}
    allowed = under_line
    for (added, removed), within in (
        (("diffAddedDimmed", "diffRemovedDimmed"), under_line),
        (("diffAdded", "diffRemoved"), under_word),
        (("diffAddedWord", "diffRemovedWord"), every),
    ):
        candidates = np.flatnonzero(allowed & within)
        if not len(candidates):
            raise ValueError(f"no diff pair meets the floors at {added}")
        p = int(candidates[np.argmax(value[candidates])])
        out[added] = tps.to_hex(lin_a[pa[p]][None])[0]
        out[removed] = tps.to_hex(lin_r[pr[p]][None])[0]
        allowed = (x >= x[p] + step) & (y >= y[p] + step)
    return {k: out[k] for pair in DIFF_LIGHTNESS for k in pair}


def family_diff(problem: Problem, roles: dict[str, dict], foreground: str) -> dict:
    """The family's diff search: salient or anchored when it records one, else
    least chroma."""
    if problem.family.get("diffSearch", {}).get("objective") == "salient":
        return search_salient_diff(problem, roles, foreground)
    if "addedChroma" in problem.family.get("diffSearch", {}):
        raise ValueError("addedChroma needs the salient diff objective")
    if "diffSearch" in problem.family:
        return search_anchored_diff(problem, roles, foreground)
    return search_diff(problem, roles, foreground)


def claude_ui(base: dict, family: dict, ansi: list[str]) -> dict:
    """Claude Code UI colors, with the family's status keys taken from ANSI slots."""
    ui = dict(base)
    for key, slot in family.get("claudeStatus", {}).items():
        ui[key] = ansi[int(slot)]
    return ui


class CheckFailed(ValueError):
    """The best start's rounded hex misses a floor that check holds."""


def build(
    family: dict,
    base_spec: dict,
    seeds: list[int],
    iters: int,
    tolerance: float | None = None,
    background: str = BLACK,
) -> dict:
    """The palette at the strictest identity level; when its rounded hex
    misses a floor, the search reruns with wider margins (MARGIN_BOOSTS)."""
    failure = None
    for boost in MARGIN_BOOSTS:
        try:
            spec = build_at(
                family, base_spec, seeds, iters, tolerance, background, boost
            )
        except CheckFailed as error:
            failure = error
            continue
        if boost != 1.0:
            spec["anchor"]["marginBoost"] = boost
        return spec
    raise failure


def build_at(
    family: dict,
    base_spec: dict,
    seeds: list[int],
    iters: int,
    tolerance: float | None,
    background: str,
    boost: float,
) -> dict:
    thresholds = dict(base_spec["thresholds"])
    thresholds.update(family.get("thresholds", {}))
    if tolerance is None:
        tolerance = float(family.get("buildTolerance", BUILD_TOLERANCE))
    best = None
    tried = []
    # Identity levels from strictest to loosest: hue band and chroma ceiling
    # loosen together; at equal rank the hue band stays tighter.
    levels = sorted(
        itertools.product(range(len(HUE_BANDS)), range(len(CEILINGS))),
        key=lambda bc: (bc[0] + bc[1], bc[0]),
    )
    # Each level tries the convex radial floor, then the full-chroma floor:
    # the second admits more palettes, and SLSQP can miss points of the
    # first inside it, so neither form alone finds every feasible level.
    for band_index, ceiling_index in levels:
        band, ceiling = HUE_BANDS[band_index], CEILINGS[ceiling_index]
        for form in FLOOR_FORMS:
            candidate = Problem(
                family, thresholds, band, ceiling, form, background, boost
            )
            least = -math.inf
            for seed in seeds:
                lch, distance, worst = candidate.project(seed, iters)
                least = max(least, worst)
                if worst >= -tolerance and (best is None or distance < best[1]):
                    best = (lch, distance, seed)
                    problem = candidate
            tried.append(
                {
                    "hueBand": band,
                    "chromaCeiling": list(ceiling),
                    "chromaFloor": form,
                    "worstConstraint": round(least, 5),
                }
            )
            if best is not None:
                break
        if best is not None:
            break
    if best is None:
        raise ValueError(f"no start met every floor in any hue band: {tried}")
    lch, distance, seed = best
    # The tolerance spends the contrast and separation margins, but the glare
    # cap carries none; each emitted color meets it on its rounded hex.
    lch = np.array(
        [
            glare_capped(c, thresholds["maxContrast"], 0.0, problem.background)
            for c in lch
        ]
    )
    roles_in = family["roles"]
    code_roles = {}
    for r in ROLE_NAMES:
        entry = {"color": to_hex(lch[problem.index[roles_in[r]["color"]]])}
        for flag in ("bold", "italic"):
            if roles_in[r].get(flag):
                entry[flag] = True
        code_roles[r] = entry
    foreground = code_roles["plain"]["color"]
    anchors = {}
    for r in ROLE_NAMES:
        name = roles_in[r]["color"]
        target = to_hex(clamp_chroma(np.array([problem.targets[name]]))[0])
        got = code_roles[r]["color"]
        anchors[r] = {
            "source": name,
            "anchor": target,
            "anchorLch": [
                round(float(problem.targets[name][0]), 5),
                round(float(problem.targets[name][1]), 5),
                round(math.degrees(float(problem.targets[name][2])) % 360, 3),
            ],
            "deltaEOk": round(
                float(
                    np.linalg.norm(
                        np.array(tp.linear_to_oklab(tp.linear_rgb(got)))
                        - np.array(tp.linear_to_oklab(tp.linear_rgb(target)))
                    )
                ),
                4,
            ),
        }
    ansi = build_ansi(problem, lch)
    description = family["outputDescription"]
    suffix = ""
    if problem.background != BLACK:
        suffix = f" on {problem.background}"
        description = description.replace(
            "pure-black OLED background", f"{problem.background} background"
        )
    spec = {
        "name": family["outputName"] + suffix,
        "schemaVersion": base_spec["schemaVersion"],
        "description": description,
        "background": problem.background,
        "foreground": foreground,
        "ansi": ansi,
        "codeRoles": code_roles,
        "claudeAnsiRoles": dict(CLAUDE_ANSI_ROLES),
        "diff": family_diff(problem, code_roles, foreground),
        "claudeUi": claude_ui(base_spec["claudeUi"], family, ansi),
        "thresholds": thresholds,
        "dimRoles": sorted(problem.dim),
        "simulation": base_spec["simulation"],
        "anchor": {
            "family": family["family"],
            "merge": "mean Oklab lightness and chroma of the dark flavors, chroma-weighted circular mean hue",
            "weights": {"lightness": 1.0, "chroma": CHROMA_WEIGHT, "hue": HUE_WEIGHT},
            "hueBand": problem.band,
            "chromaCeiling": list(problem.ceiling_rule),
            "chromaFloor": problem.floor,
            "bandsTried": tried,
            "identity": (
                f"anchor chroma {CHROMATIC} or more: hue within the band, chroma from "
                f"{IDENTITY_CHROMA} of the anchor to the chroma ceiling, "
                f"the floor on the component along the anchor hue (radial) or "
                f"on the full chroma (chroma), as chromaFloor records; "
                f"max(scale times the anchor, anchor plus addend); "
                f"below it: chroma at most max({PLAIN_CHROMA}, anchor)"
            ),
            "optimizer": "SLSQP, start 0 at the anchor, others perturbed from it",
            "start": seed,
            "maxIterations": iters,
            **(
                {"background": problem.background}
                if problem.background != BLACK
                else {}
            ),
            "acceptTolerance": tolerance,
            "distance": round(distance, 5),
            "roles": anchors,
        },
        "provenance": family["outputProvenance"],
    }
    failed = [f for f in tp.check(spec) if f.status == "FAIL"]
    if failed:
        raise CheckFailed(
            "the emitted spec fails check: "
            + "; ".join(f"{f.check} {f.detail} {f.value:.3f}" for f in failed)
        )
    return spec


def consensus(families: list[dict]) -> dict:
    """A family whose flavors are the merged anchors of other families.

    Each source family votes once per role, by its role colors; slot 1 of the
    ANSI palette takes each family's ANSI red. The anchor of the result is the
    mean lightness and chroma and the chroma-weighted circular mean hue of
    the votes: the point the families meet in the middle.
    """
    flavors = {}
    for family in families:
        targets = anchor(family)
        hexes = {n: to_hex(clamp_chroma(np.array([v]))[0]) for n, v in targets.items()}
        dark = next(f for f in family["flavors"].values() if f["dark"])
        colors = {r: hexes[spec["color"]] for r, spec in family["roles"].items()}
        colors["red"] = (
            dark["ansi"][1] if "ansi" in dark else hexes[family["ansi"]["1"]]
        )
        colors["added"] = hexes[family["diff"]["added"]]
        colors["removed"] = hexes[family["diff"]["removed"]]
        flavors[family["family"]] = {"dark": True, "colors": colors}
    styles = families[0]["roles"]
    return {
        "family": "Consensus of " + ", ".join(f["family"] for f in families),
        "description": "Each role at the mean of the merged anchors of the source families.",
        "sources": [{"family": f["family"]} for f in families],
        "roles": {
            r: {**{k: v for k, v in s.items() if k != "color"}, "color": r}
            for r, s in styles.items()
        },
        "ansi": {
            "1": "red",
            "2": "string",
            "3": "type",
            "4": "function",
            "5": "keyword",
            "6": "constant",
        },
        "diff": {"added": "added", "removed": "removed"},
        "thresholds": families[0].get("thresholds", {}),
        "dimRoles": ["comment"],
        "flavors": flavors,
        "outputName": "Consensus Daltonized OLED",
        "outputDescription": "The code roles where the source families meet in the middle, moved the least distance that meets the OpenPerception terminal floors on a pure-black OLED background.",
        "outputProvenance": 'tools/terminal_palette_family.py consensus, then build; anchor merge, identity level and distance under "anchor".',
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("consensus")
    c.add_argument("--family", type=Path, nargs="+", required=True)
    c.add_argument("--out", type=Path, required=True)
    a = sub.add_parser("anchor")
    a.add_argument("--family", type=Path, required=True)
    b = sub.add_parser("build")
    b.add_argument("--family", type=Path, required=True)
    b.add_argument("--base", type=Path, default=tp.SPEC_PATH)
    b.add_argument("--out", type=Path)
    b.add_argument("--seeds", type=int, nargs="+", default=list(range(8)))
    b.add_argument("--iters", type=int, default=400)
    b.add_argument("--tolerance", type=float)
    b.add_argument(
        "--background",
        default=BLACK,
        help="terminal background as #rrggbb; the floors, glare cap, ANSI slot 0 and diff levels follow it",
    )
    d = sub.add_parser("diff")
    d.add_argument("--family", type=Path, required=True)
    d.add_argument("--spec", type=Path, required=True)
    d.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.command == "build" and not re.fullmatch(
        r"#[0-9a-fA-F]{6}", args.background
    ):
        parser.error(f"--background {args.background!r} is not #rrggbb")
    if args.command == "consensus":
        families = [json.loads(p.read_text(encoding="utf-8")) for p in args.family]
        text = json.dumps(consensus(families), indent=2, ensure_ascii=False) + "\n"
        args.out.write_text(text, encoding="utf-8")
        return 0
    family = json.loads(args.family.read_text(encoding="utf-8"))
    if args.command == "anchor":
        for name, (lightness, chroma, hue) in anchor(family).items():
            print(
                f"{name:<10} L {lightness:.3f} C {chroma:.3f} h {math.degrees(hue) % 360:6.1f}"
            )
        return 0
    if args.command == "diff":
        # The code roles stay as built; only the diff backgrounds and the
        # status colors that the family maps to ANSI slots are recomputed.
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        merged = dict(spec["thresholds"], **family.get("thresholds", {}))
        if merged != spec["thresholds"]:
            changed = sorted(
                k for k in merged if merged[k] != spec["thresholds"].get(k)
            )
            raise SystemExit(
                f"family thresholds {changed} differ from the spec's; the diff "
                "floors would change, so rebuild the spec"
            )
        problem = Problem(family, spec["thresholds"], background=spec["background"])
        if sorted(problem.dim) != sorted(spec["dimRoles"]):
            raise SystemExit(
                f"family dimRoles {sorted(problem.dim)} differ from the spec's "
                f"{sorted(spec['dimRoles'])}; the diff contrast floors would change"
            )
        spec["diff"] = family_diff(problem, spec["codeRoles"], spec["foreground"])
        spec["claudeUi"] = claude_ui(spec["claudeUi"], family, spec["ansi"])
    else:
        spec = build(
            family,
            tp.load_spec(args.base),
            args.seeds,
            args.iters,
            args.tolerance,
            args.background,
        )
    text = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
