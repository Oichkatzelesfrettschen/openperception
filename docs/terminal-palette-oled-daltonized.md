# Terminal palette: OpenPerception OLED Daltonized

`tokens/terminal-oled-daltonized.json` defines the colors a terminal draws on a
pure-black (OLED) background: the 16 ANSI slots, the foreground, eight code
roles with font-style redundancy, Claude Code diff backgrounds, and the Claude
Code interface accents. `tools/terminal_palette.py` checks it and writes the
tracked outputs in `tokens/terminal/`.

## Why a terminal needs its own check

A terminal paints source code in a few colors at once, all of them on one
background, so every pair of colors that shares a screen has to stay apart.
Claude Code 2.1.353 colors the fenced code blocks in its replies with the
16-color ANSI palette alone (keyword: slot 12, type: slot 6, number and
comment: slot 2, string: slot 1, function: slot 3, decorator: slot 8, every
other token: the foreground). The terminal palette therefore decides how those
blocks read, whatever Claude Code theme is active.

## What the check measures

- **Separation.** For each group of colors that shares a screen (the eight
  code roles, the six Claude Code ANSI roles plus the foreground, and the six
  base ANSI hues) it takes the minimum pairwise Oklab distance under normal
  vision and under protan, deutan and tritan dichromacy simulated with the
  Machado 2009 matrices at severity 1.0. The floor is 0.10.
- **Contrast.** WCAG 2 contrast against the background: 7:1 for text roles,
  4.5:1 for dim roles (comments) and ANSI slots, and at most 18:1 to limit
  glare and halation on a black panel.
- **Diffs.** Foreground contrast on each diff background (4.5:1) and the added
  versus removed background distance under each simulation (0.10).

The floor of 0.10 sits below the 0.15 of GATE-003 in
`tools/validators/cvd.py`, which judges two or three UI roles. Eight text
colors that all clear 7:1 on black leave less room: the search below reached
0.110 at best. Font style carries the redundant cue that SC 1.4.1 asks for:
keywords are bold and comments italic in every output that supports styles.

## Result (measured with `python3 tools/terminal_palette.py check`)

| Group | Normal | Protan | Deutan | Tritan |
|---|---|---|---|---|
| Code roles | 0.121 | 0.110 | 0.110 | 0.110 |
| Claude Code ANSI roles | 0.121 | 0.110 | 0.111 | 0.110 |
| Base ANSI hues | 0.124 | 0.113 | 0.112 | 0.110 |

The earlier GNOME Console palette "Dracula OLED Daltonized" measures 0.056 for
keyword against decorator under tritan simulation, and its strings reach
5.3:1; `tools/tests/test_terminal_palette.py` keeps it as the known-bad input.

## How the colors were chosen

A seeded random search, then local refinement in OKLCH, maximized the minimum
pairwise distance across the four vision modes under per-role hue windows,
chroma floors, a lightness cap of 0.90 against glare, a neutral foreground and
the contrast floors above. The search is exploratory: the spec records its
output, and the check, not the search, is the acceptance test.

## Outputs

| Target | File | Consumer |
|---|---|---|
| `claude-theme` | `tokens/terminal/claude-theme.json` | `~/.claude/themes/<slug>.json` (base `dark-daltonized`) |
| `kgx-livery` | `tokens/terminal/kgx-livery.gvariant` | GNOME Console `custom-liveries` entry |
| `tmtheme` | `tokens/terminal/openperception-oled-daltonized.tmTheme` | bat and delta (`~/.config/bat/themes`, then `bat cache --build`) |
| `mod-palette` | `tokens/terminal/mod-palette.json` | `examples/terminal/claude-code-mod/`, a Claude Code mod that recolors reply code blocks by role |

`make terminal-palette-emit` regenerates them;
`test_tracked_outputs_match_generator` fails when a tracked file drifts from
the generator, and `test_mod_roles_match_palette` fails when the mod's role
colors drift from the spec. The mod's own tests run with
`claude plugin test examples/terminal/claude-code-mod`.

## Sources

- Machado, Oliveira and Fernandes, "A Physiologically-based Model for
  Simulation of Color Vision Deficiency", IEEE TVCG 15(6), 2009; the matrices
  equal `machado_2009_matrices[...][10]` in
  `algorithms/DaltonLens-Python/daltonlens/simulate.py` (checked by test).
- Björn Ottosson, "A perceptual color space for image processing" (Oklab),
  2020; the conversion matches `tools/okcolor.py`.
- WCAG 2.2 SC 1.4.1, 1.4.3 and 1.4.6, as listed in
  `specs/REFERENCES_BIBLIOGRAPHY.md`.
- Prior palettes consulted as design leads, not re-read for this change:
  Okabe and Ito, Color Universal Design (2008); Wong, "Points of view: Color
  blindness", Nature Methods 8, 441 (2011); Paul Tol's qualitative schemes;
  Petroff, "Accessible Color Sequences for Data Visualization",
  arXiv:2107.02270; the Modus themes' deuteranopia and tritanopia variants.
