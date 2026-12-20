#!/usr/bin/env python3
"""
Terminal palette check and emitters for tokens/terminal-oled-daltonized.json.

WHY: A terminal paints code in a handful of colors on one background, so the
     colors that share a screen must stay separable for readers with color
     vision deficiency and keep enough contrast on a pure-black OLED panel.
WHAT: `check` measures every pair of code roles (and every pair of the six
     base ANSI hues) after Machado 2009 dichromacy simulation in Oklab, plus
     WCAG 2 contrast against the background; `emit` writes the Claude Code
     theme, the GNOME Console palette, a bat/delta tmTheme and the role colors
     a terminal recoloring mod reads.
HOW: python3 tools/terminal_palette.py check
     python3 tools/terminal_palette.py emit --target claude-theme --out PATH
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape


sys.path.insert(0, str(Path(__file__).resolve().parent))

from okcolor import hex_to_srgb, srgb_to_linear


ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "tokens" / "terminal-oled-daltonized.json"

# Machado, Oliveira and Fernandes (2009), severity 1.0, linear-RGB matrices;
# the same values as machado_2009_matrices[...][10] in
# algorithms/DaltonLens-Python/daltonlens/simulate.py.
MACHADO_2009_FULL: dict[str, tuple[tuple[float, float, float], ...]] = {
    "protan": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deutan": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritan": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
}

# Brettel, Viénot and Mollon (1997), two half-plane projections chosen by the
# sign of a separation-plane normal; linear-RGB forms of the values that
# Simulator_Brettel1997 in algorithms/DaltonLens-Python/daltonlens/simulate.py
# computes (Smith-Pokorny LMS, sRGB white as the neutral axis). The model is
# the tritan reference there; Machado 2009 alone passed a palette whose
# Brettel tritan separation was 0.092.
BRETTEL_1997: dict[str, dict[str, tuple]] = {
    "protan": {
        "t1": (
            (0.149803, 1.195478, -0.345281),
            (0.107645, 0.848638, 0.043717),
            (0.003837, -0.005395, 1.001558),
        ),
        "t2": (
            (0.145700, 1.161718, -0.307418),
            (0.108164, 0.852913, 0.038923),
            (0.003855, -0.005243, 1.001387),
        ),
        "n": (0.000478, 0.003930, -0.004408),
    },
    "deutan": {
        "t1": (
            (0.364774, 0.863811, -0.228585),
            (0.262937, 0.642445, 0.094617),
            (-0.020062, 0.027281, 0.992781),
        ),
        "t2": (
            (0.372985, 0.881658, -0.254643),
            (0.259539, 0.635058, 0.105404),
            (-0.019803, 0.027845, 0.991958),
        ),
        "n": (-0.002810, -0.006109, 0.008919),
    },
    "tritan": {
        "t1": (
            (1.012773, 0.135485, -0.148257),
            (-0.012433, 0.868121, 0.144312),
            (0.075891, 0.805002, 0.119107),
        ),
        "t2": (
            (0.936781, 0.189790, -0.126571),
            (0.061537, 0.815260, 0.123203),
            (-0.375624, 1.127665, 0.247958),
        ),
        "n": (0.039015, -0.027881, -0.011134),
    },
}

VISION_MODES = (
    "normal",
    "protan",
    "deutan",
    "tritan",
    "brettel-protan",
    "brettel-deutan",
    "brettel-tritan",
)
DIFF_LEVELS = (
    ("diffAdded", "diffRemoved"),
    ("diffAddedDimmed", "diffRemovedDimmed"),
    ("diffAddedWord", "diffRemovedWord"),
)
BASE_HUES = ("red", "green", "yellow", "blue", "magenta", "cyan")


@dataclass(frozen=True)
class Finding:
    check: str
    status: str
    detail: str
    value: float
    threshold: float


def linear_rgb(hex_color: str) -> tuple[float, float, float]:
    r, g, b = hex_to_srgb(hex_color)
    return srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b)


def simulate(lin: tuple[float, float, float], mode: str) -> tuple[float, float, float]:
    if mode == "normal":
        return lin
    if mode.startswith("brettel-"):
        p = BRETTEL_1997[mode.removeprefix("brettel-")]
        side = sum(n * v for n, v in zip(p["n"], lin, strict=True))
        m = p["t1"] if side >= 0 else p["t2"]
    else:
        m = MACHADO_2009_FULL[mode]
    out = tuple(
        m[i][0] * lin[0] + m[i][1] * lin[1] + m[i][2] * lin[2] for i in range(3)
    )
    return tuple(min(1.0, max(0.0, v)) for v in out)  # type: ignore[return-value]


def linear_to_oklab(lin: tuple[float, float, float]) -> tuple[float, float, float]:
    rl, gl, bl = lin
    l_ = 0.4122214708 * rl + 0.5363325363 * gl + 0.0514459929 * bl
    m_ = 0.2119034982 * rl + 0.6806995451 * gl + 0.1073969566 * bl
    s_ = 0.0883024619 * rl + 0.2817188376 * gl + 0.6299787005 * bl
    lc, mc, sc = (math.copysign(abs(v) ** (1 / 3), v) for v in (l_, m_, s_))
    return (
        0.2104542553 * lc + 0.7936177850 * mc - 0.0040720468 * sc,
        1.9779984951 * lc - 2.4285922050 * mc + 0.4505937099 * sc,
        0.0259040371 * lc + 0.7827717662 * mc - 0.8086757660 * sc,
    )


def cvd_distance(hex_a: str, hex_b: str, mode: str) -> float:
    pa = linear_to_oklab(simulate(linear_rgb(hex_a), mode))
    pb = linear_to_oklab(simulate(linear_rgb(hex_b), mode))
    return math.dist(pa, pb)


def luminance(lin: tuple[float, float, float]) -> float:
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def relative_luminance(hex_color: str) -> float:
    return luminance(linear_rgb(hex_color))


def simulated_contrast(hex_color: str, bg: str, mode: str) -> float:
    la = luminance(simulate(linear_rgb(hex_color), mode))
    lb = luminance(simulate(linear_rgb(bg), mode))
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def contrast_ratio(hex_a: str, hex_b: str) -> float:
    la, lb = relative_luminance(hex_a), relative_luminance(hex_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def load_spec(path: Path = SPEC_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def role_colors(spec: dict) -> dict[str, str]:
    return {name: role["color"] for name, role in spec["codeRoles"].items()}


def claude_ansi_colors(spec: dict) -> dict[str, str]:
    colors = {
        role: spec["ansi"][slot] for role, slot in spec["claudeAnsiRoles"].items()
    }
    colors["plain"] = spec["foreground"]
    return colors


def min_pair(colors: dict[str, str], mode: str) -> tuple[float, str]:
    best = (math.inf, "")
    for (na, ca), (nb, cb) in itertools.combinations(colors.items(), 2):
        d = cvd_distance(ca, cb, mode)
        if d < best[0]:
            best = (d, f"{na}~{nb}")
    return best


def check(spec: dict) -> list[Finding]:
    t = spec["thresholds"]
    bg = spec["background"]
    findings: list[Finding] = []

    groups = {
        "code-roles": role_colors(spec),
        "claude-ansi-roles": claude_ansi_colors(spec),
        "base-hues": dict(zip(BASE_HUES, spec["ansi"][1:7], strict=True)),
    }
    for group, colors in groups.items():
        for mode in VISION_MODES:
            d, pair = min_pair(colors, mode)
            status = "PASS" if d >= t["minCvdDistance"] else "FAIL"
            findings.append(
                Finding(f"{group}/{mode}", status, pair, d, t["minCvdDistance"])
            )

    dim = set(spec.get("dimRoles", []))
    for name, color in role_colors(spec).items():
        floor = t["minDimContrast"] if name in dim else t["minTextContrast"]
        c = contrast_ratio(color, bg)
        status = "PASS" if floor <= c <= t["maxContrast"] else "FAIL"
        findings.append(Finding(f"contrast/{name}", status, color, c, floor))
        for mode in VISION_MODES[1:]:
            sc = simulated_contrast(color, bg, mode)
            status = "PASS" if sc >= floor else "FAIL"
            findings.append(
                Finding(f"contrast-{mode}/{name}", status, color, sc, floor)
            )

    for slot, color in enumerate(spec["ansi"][1:], start=1):
        c = contrast_ratio(color, bg)
        status = "PASS" if t["minDimContrast"] <= c <= t["maxContrast"] else "FAIL"
        findings.append(
            Finding(f"contrast/ansi{slot}", status, color, c, t["minDimContrast"])
        )

    for key, color in spec["diff"].items():
        c = contrast_ratio(spec["foreground"], color)
        status = "PASS" if c >= t["minDiffTextContrast"] else "FAIL"
        findings.append(
            Finding(f"diff-text/{key}", status, color, c, t["minDiffTextContrast"])
        )
        # delta draws syntax colors over the diff backgrounds.
        for name, role in role_colors(spec).items():
            floor = t["minDiffDimContrast"] if name in dim else t["minDiffTextContrast"]
            c = contrast_ratio(role, color)
            status = "PASS" if c >= floor else "FAIL"
            findings.append(
                Finding(f"diff-syntax/{key}/{name}", status, role, c, floor)
            )

    # Typography is the achromat channel: roles that share a font style must
    # differ in gray level, since luminance is all an achromat sees.
    floor = t.get("minAchromatDistance")
    if floor is not None:
        roles = spec["codeRoles"]
        for (na, ra), (nb, rb) in itertools.combinations(roles.items(), 2):
            if (bool(ra.get("bold")), bool(ra.get("italic"))) != (
                bool(rb.get("bold")),
                bool(rb.get("italic")),
            ):
                continue
            gap = abs(
                relative_luminance(ra["color"]) ** (1 / 3)
                - relative_luminance(rb["color"]) ** (1 / 3)
            )
            status = "PASS" if gap >= floor else "FAIL"
            findings.append(
                Finding(f"achromat-style/{na}~{nb}", status, "", gap, floor)
            )

    for added, removed in DIFF_LEVELS:
        for mode in VISION_MODES:
            d = cvd_distance(spec["diff"][added], spec["diff"][removed], mode)
            status = "PASS" if d >= t["minCvdDistance"] else "FAIL"
            findings.append(
                Finding(
                    f"diff-added-removed/{added}/{mode}",
                    status,
                    f"{added}~{removed}",
                    d,
                    t["minCvdDistance"],
                )
            )
    return findings


def emit_claude_theme(spec: dict) -> dict:
    overrides = dict(spec["claudeUi"])
    overrides["text"] = spec["foreground"]
    overrides.update(spec["diff"])
    return {"name": spec["name"], "base": "dark-daltonized", "overrides": overrides}


def _gvariant_rgb(hex_color: str) -> str:
    r, g, b = hex_to_srgb(hex_color)
    return f"({r:.6f}, {g:.6f}, {b:.6f})"


def livery_uuid(spec: dict) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "openperception:" + spec["name"]))


def emit_kgx_livery(spec: dict) -> str:
    """One GNOME Console custom livery entry, as GVariant text."""
    colours = ", ".join(_gvariant_rgb(c) for c in spec["ansi"])
    half = (
        f"{{'foreground': <{_gvariant_rgb(spec['foreground'])}>, "
        f"'background': <{_gvariant_rgb(spec['background'])}>, "
        f"'colours': <[{colours}]>}}"
    )
    uid = livery_uuid(spec)
    return (
        f"'{uid}': <{{'uuid': <'{uid}'>, 'name': <'{spec['name']}'>, "
        f"'day': <{half}>, 'night': <{half}>}}>"
    )


TMTHEME_SCOPES: tuple[tuple[str, str, str], ...] = (
    ("Comment", "comment, punctuation.definition.comment", "comment"),
    ("String", "string, constant.character.escape", "string"),
    ("Number", "constant.numeric", "number"),
    (
        "Constant",
        "constant.language, constant.other, support.constant, variable.other.constant",
        "constant",
    ),
    ("Keyword", "keyword, storage.modifier, keyword.operator.word", "keyword"),
    (
        "Type",
        "entity.name.type, entity.name.class, support.type, support.class, storage.type",
        "type",
    ),
    (
        "Function",
        "entity.name.function, support.function, meta.function-call entity.name.function",
        "function",
    ),
    ("Heading", "markup.heading, entity.name.section", "keyword"),
    (
        "Key",
        "meta.mapping.key string, support.type.property-name, entity.name.tag",
        "type",
    ),
)


def _dict_xml(items: dict[str, str], indent: str) -> str:
    rows = [
        f"{indent}<key>{escape(k)}</key>\n{indent}<string>{escape(v)}</string>"
        for k, v in items.items()
    ]
    return "\n".join(rows)


def emit_tmtheme(spec: dict) -> str:
    roles = spec["codeRoles"]
    base = {
        "background": spec["background"],
        "foreground": spec["foreground"],
        "caret": spec["foreground"],
        "selection": "#2a2d3a",
        "lineHighlight": "#111111",
        "gutterForeground": roles["comment"]["color"],
    }
    entries = [
        f"\t\t<dict>\n\t\t\t<key>settings</key>\n\t\t\t<dict>\n{_dict_xml(base, chr(9) * 4)}\n\t\t\t</dict>\n\t\t</dict>"
    ]
    for name, scope, role in TMTHEME_SCOPES:
        settings = {"foreground": roles[role]["color"]}
        style = " ".join(
            s
            for s, flag in (
                ("bold", roles[role].get("bold")),
                ("italic", roles[role].get("italic")),
            )
            if flag
        )
        if style:
            settings["fontStyle"] = style
        entries.append(
            f"\t\t<dict>\n\t\t\t<key>name</key>\n\t\t\t<string>{escape(name)}</string>\n"
            f"\t\t\t<key>scope</key>\n\t\t\t<string>{escape(scope)}</string>\n"
            f"\t\t\t<key>settings</key>\n\t\t\t<dict>\n{_dict_xml(settings, chr(9) * 4)}\n\t\t\t</dict>\n\t\t</dict>"
        )
    for name, scope, key in (
        ("Inserted", "markup.inserted", "diffAddedWord"),
        ("Deleted", "markup.deleted", "diffRemovedWord"),
    ):
        entries.append(
            f"\t\t<dict>\n\t\t\t<key>name</key>\n\t\t\t<string>{name}</string>\n"
            f"\t\t\t<key>scope</key>\n\t\t\t<string>{scope}</string>\n"
            f"\t\t\t<key>settings</key>\n\t\t\t<dict>\n{_dict_xml({'background': spec['diff'][key]}, chr(9) * 4)}\n\t\t\t</dict>\n\t\t</dict>"
        )
    body = "\n".join(entries)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n<dict>\n'
        f"\t<key>name</key>\n\t<string>{escape(spec['name'])}</string>\n"
        f"\t<key>settings</key>\n\t<array>\n{body}\n\t</array>\n"
        "</dict>\n</plist>\n"
    )


def emit_mod_palette(spec: dict) -> dict:
    return {
        "name": spec["name"],
        "foreground": spec["foreground"],
        "roles": spec["codeRoles"],
    }


EMITTERS = {
    "claude-theme": lambda s: json.dumps(emit_claude_theme(s), indent=2) + "\n",
    "kgx-livery": lambda s: emit_kgx_livery(s) + "\n",
    "tmtheme": emit_tmtheme,
    "mod-palette": lambda s: json.dumps(emit_mod_palette(s), indent=2) + "\n",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--spec", type=Path, default=SPEC_PATH)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    emit = sub.add_parser("emit")
    emit.add_argument("--target", choices=sorted(EMITTERS), required=True)
    emit.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    spec = load_spec(args.spec)

    if args.command == "check":
        findings = check(spec)
        for f in findings:
            print(
                f"{f.status} {f.check}: {f.detail} {f.value:.3f} (threshold {f.threshold})"
            )
        failed = [f for f in findings if f.status == "FAIL"]
        print(f"{len(findings) - len(failed)} passed, {len(failed)} failed")
        return 1 if failed else 0

    text = EMITTERS[args.target](spec)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
