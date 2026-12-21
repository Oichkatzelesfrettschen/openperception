#!/usr/bin/env python3
"""
Render terminal palettes as a code and diff sample under simulated vision.

WHY: The floors in tools/terminal_palette.py decide whether colors stay apart;
     whether a palette looks right takes a rendered sample, seen the way each
     reader sees it.
WHAT: One row per palette spec (and, with --family, one row of the family's
     merged anchor colors); columns for normal vision, Brettel 1997 protan,
     deutan and tritan at full severity, and achromatopsia (luminance only).
     Each cell draws a short JavaScript sample in the spec's code roles and
     font styles and four diff lines on its diff backgrounds.
HOW: python3 tools/terminal_palette_preview.py --spec tokens/terminal-dracula-daltonized.json \
         --family tokens/upstream/dracula.json --out preview.png
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "algorithms" / "DaltonLens-Python"))

import terminal_palette as tp  # noqa: E402
import terminal_palette_family as tf  # noqa: E402

from daltonlens import simulate  # noqa: E402


SAMPLE = [
    "/** Once upon a time... */",
    "class Vampire extends Monster {",
    "  constructor(props) {",
    "    this.location = props.location;",
    '    this.weaknesses = ["Sunlight", "Garlic"];',
    "  }",
    "  get age() {",
    "    return this.calcAge(1476 - 1428);",
    "  }",
    "}",
    "// ...there was a guy named Vlad",
    "const Dracula = new Vampire({ alive: false });",
]
DIFF = [
    ("removed", "-  return this.deathDate - this.birthDate;"),
    ("added", "+  return Math.max(0, this.deathDate - this.birthDate);"),
    ("removedDimmed", "-  const unused = null;"),
    ("addedDimmed", "+  const ready = true;"),
]
KEYWORDS = {"class", "extends", "constructor", "get", "return", "const", "new"}
CONSTANTS = {"this", "true", "false", "null", "undefined"}
TOKEN = re.compile(r'"[^"]*"|\d+|[A-Za-z_]\w*|\s+|.')
FONT_DIRS = (Path("/usr/share/fonts/TTF"), Path("/usr/share/fonts/truetype/dejavu"))
FONT_NAMES = {
    "regular": ("FantasqueSansMNerdFontMono-Regular.ttf", "DejaVuSansMono.ttf"),
    "bold": ("FantasqueSansMNerdFontMono-Bold.ttf", "DejaVuSansMono-Bold.ttf"),
    "italic": ("FantasqueSansMNerdFontMono-Italic.ttf", "DejaVuSansMono-Oblique.ttf"),
    "bolditalic": (
        "FantasqueSansMNerdFontMono-BoldItalic.ttf",
        "DejaVuSansMono-BoldOblique.ttf",
    ),
}
SIZE = 15
LINE = 20
WIDTH = 560


def fonts() -> dict[str, ImageFont.ImageFont]:
    out = {}
    for style, names in FONT_NAMES.items():
        path = next((d / n for n in names for d in FONT_DIRS if (d / n).exists()), None)
        out[style] = (
            ImageFont.truetype(str(path), SIZE) if path else ImageFont.load_default()
        )
    return out


def classify(line: str) -> list[tuple[str, str]]:
    if line.lstrip().startswith(("/*", "//", "*")):
        return [(line, "comment")]
    tokens = TOKEN.findall(line)
    out = []
    for i, tok in enumerate(tokens):
        nxt = next((t for t in tokens[i + 1 :] if not t.isspace()), "")
        if tok.startswith('"'):
            role = "string"
        elif tok.isdigit():
            role = "number"
        elif tok in KEYWORDS:
            role = "keyword"
        elif tok in CONSTANTS:
            role = "constant"
        elif tok[:1].isupper():
            role = "type"
        elif re.match(r"[A-Za-z_]", tok) and nxt == "(":
            role = "function"
        else:
            role = "plain"
        out.append((tok, role))
    return out


def style_of(role: dict) -> str:
    bold, italic = bool(role.get("bold")), bool(role.get("italic"))
    return {(0, 0): "regular", (1, 0): "bold", (0, 1): "italic", (1, 1): "bolditalic"}[
        (bold, italic)
    ]


def rgb(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def render(spec: dict, label: str, font: dict) -> Image.Image:
    height = LINE * (len(SAMPLE) + len(DIFF) + 3)
    img = Image.new("RGB", (WIDTH, height), rgb(spec["background"]))
    draw = ImageDraw.Draw(img)
    draw.text((8, 4), label, fill=rgb(spec["foreground"]), font=font["bold"])
    roles = spec["codeRoles"]
    y = LINE + 10
    for line in SAMPLE:
        x = 8
        for text, role in classify(line):
            f = font[style_of(roles[role])]
            draw.text((x, y), text, fill=rgb(roles[role]["color"]), font=f)
            x += draw.textlength(text, font=f)
        y += LINE
    y += LINE // 2
    diff = spec.get("diff", {})
    for kind, line in DIFF:
        key = "diff" + kind[0].upper() + kind[1:]
        if key in diff:
            draw.rectangle([0, y - 2, WIDTH, y + LINE - 3], fill=rgb(diff[key]))
        x = 8
        for text, role in classify(line[1:]):
            f = font[style_of(roles[role])]
            draw.text(
                (x, y),
                (line[0] if x == 8 else "") + text if x == 8 else text,
                fill=rgb(roles[role]["color"]),
                font=f,
            )
            x += draw.textlength(
                (line[0] if x == 8 else "") + text if x == 8 else text, font=f
            )
        y += LINE
    return img


def views(img: Image.Image) -> list[Image.Image]:
    arr = np.asarray(img)
    sim = simulate.Simulator_Brettel1997()
    d = simulate.Deficiency
    out = [img]
    for deficiency in (d.PROTAN, d.DEUTAN, d.TRITAN):
        out.append(Image.fromarray(sim.simulate_cvd(arr, deficiency, severity=1.0)))
    lin = np.where(
        arr / 255 <= 0.04045, arr / 255 / 12.92, ((arr / 255 + 0.055) / 1.055) ** 2.4
    )
    y = lin @ np.array([0.2126, 0.7152, 0.0722])
    gray = np.where(y <= 0.0031308, 12.92 * y, 1.055 * y ** (1 / 2.4) - 0.055)
    out.append(
        Image.fromarray(
            np.repeat((gray * 255).round().astype(np.uint8)[..., None], 3, 2)
        )
    )
    return out


def family_spec(path: Path, background: str = "#000000") -> dict:
    family = json.loads(path.read_text(encoding="utf-8"))
    targets = tf.anchor(family)
    color = {
        n: tf.to_hex(tf.clamp_chroma(np.array([lch]))[0]) for n, lch in targets.items()
    }
    roles = {
        r: {
            **{k: v for k, v in spec.items() if k != "color"},
            "color": color[spec["color"]],
        }
        for r, spec in family["roles"].items()
    }

    def blend(hex_color: str, alpha: float) -> str:
        r = np.array(rgb(hex_color)) * alpha + np.array(rgb(background)) * (1 - alpha)
        return "#" + "".join(f"{int(v + 0.5):02x}" for v in r)

    added, removed = color[family["diff"]["added"]], color[family["diff"]["removed"]]
    return {
        "name": family["family"] + " (merged anchor)",
        "background": background,
        "foreground": roles["plain"]["color"],
        "codeRoles": roles,
        "diff": {
            "diffAdded": blend(added, 0.25),
            "diffRemoved": blend(removed, 0.25),
            "diffAddedDimmed": blend(added, 0.15),
            "diffRemovedDimmed": blend(removed, 0.15),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--spec", type=Path, nargs="+", required=True)
    parser.add_argument("--family", type=Path, nargs="*", default=[])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--background", default="#000000")
    args = parser.parse_args(argv)
    font = fonts()
    specs = [family_spec(p, args.background) for p in args.family]
    specs += [tp.load_spec(p) for p in args.spec]
    rows = []
    for spec in specs:
        cells = views(render(spec, spec["name"], font))
        row = Image.new(
            "RGB",
            (WIDTH * len(cells) + 4 * (len(cells) - 1), cells[0].height),
            (40, 40, 40),
        )
        for i, cell in enumerate(cells):
            row.paste(cell, (i * (WIDTH + 4), 0))
        rows.append(row)
    header = 24
    sheet = Image.new(
        "RGB", (rows[0].width, sum(r.height + 4 for r in rows) + header), (40, 40, 40)
    )
    draw = ImageDraw.Draw(sheet)
    for i, name in enumerate(("normal", "protan", "deutan", "tritan", "achromat")):
        draw.text(
            (i * (WIDTH + 4) + 8, 4), name, fill=(220, 220, 220), font=font["bold"]
        )
    y = header
    for row in rows:
        sheet.paste(row, (0, y))
        y += row.height + 4
    sheet.save(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
