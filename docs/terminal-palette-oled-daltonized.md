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
  vision and under protan, deutan and tritan dichromacy simulated two ways:
  the Machado 2009 matrices at severity 1.0, and the Brettel 1997 half-plane
  projections, the tritan reference in DaltonLens. The floor is 0.10.
- **Contrast.** WCAG 2 contrast against the background: 7:1 for text roles,
  4.5:1 for dim roles (comments) and ANSI slots, and at most 18:1 to limit
  glare and halation on a black panel. The role floors hold again after each
  dichromat simulation, because protan vision darkens long-wavelength colors.
- **Diffs.** Foreground contrast on each diff background (4.5:1). Every code
  role on every diff background, since delta and Claude Code draw syntax there
  (4.5:1 for text roles, 3:1 for dim roles). The added versus removed
  distance at the line, dimmed and word levels under each simulation (0.10).

`tools/terminal_palette_sweep.py` extends the separation check to partial
severities (Machado 2009 and Brettel 1997 from 0.05 to 1.0), Viénot 1999,
achromatopsia and blue-cone monochromacy;
`docs/terminal-palette-cvd-falsification.md` records why.

The floor of 0.10 sits below the 0.15 of GATE-003 in
`tools/validators/cvd.py`, which judges two or three UI roles. Eight text
colors that all clear 7:1 on black leave less room: the search below reached
0.113 across every model. Font style carries the redundant cue that SC 1.4.1 asks for:
keywords are bold and comments italic in every output that supports styles.

## Result (measured with `python3 tools/terminal_palette.py check`)

| Group | Normal | Machado protan | Machado deutan | Machado tritan | Brettel protan | Brettel deutan | Brettel tritan |
|---|---|---|---|---|---|---|---|
| Code roles | 0.130 | 0.117 | 0.115 | 0.113 | 0.115 | 0.114 | 0.113 |
| Claude Code ANSI roles | 0.131 | 0.121 | 0.115 | 0.113 | 0.115 | 0.115 | 0.113 |
| Base ANSI hues | 0.131 | 0.114 | 0.115 | 0.113 | 0.115 | 0.115 | 0.113 |

- Lowest text contrast under simulation: 7.07:1 (number, Brettel protan).
- Lowest dim-role contrast under simulation: 4.64:1 (comment, Brettel deutan).
- Lowest syntax contrast on a diff background: 4.86:1 (number on
  diffRemovedWord) and 3.07:1 for comments.
- Lowest added~removed distance: 0.123 (dimmed level, Brettel tritan).
- Under achromatopsia (luminance only), several role pairs sit 0.005 apart,
  and no palette within these contrast floors reaches 0.10; bold keywords and
  italic comments carry the cue that does not depend on hue.

The earlier GNOME Console palette "Dracula OLED Daltonized" measures 0.056 for
keyword against decorator under tritan simulation, and its strings reach
5.3:1; `tools/tests/test_terminal_palette.py` keeps it as the known-bad input.

## How the colors were chosen

`tools/terminal_palette_search.py roles` runs a seeded hill climb in OKLCH.
It maximizes the worst pairwise distance over normal vision, Machado 2009 at
severities 0.1 to 1.0, Viénot 1999 and Brettel 1997 at severities 0.5 and 1.0.
Its constraints are the contrast floors above, held for normal and simulated
vision with a 1 percent margin; a lightness cap against glare; and a neutral
foreground. `tools/terminal_palette_search.py diff` grids hue pairs at fixed
lightness for the diff backgrounds. The search is exploratory: the spec records
its output, and the check, not the search, is the acceptance test. The first
palette came from a search under Machado 2009 at severity 1.0 alone and failed
Brettel 1997 tritan at 0.092; the test suite keeps it as a known-bad input.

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
- Brettel, Viénot and Mollon, "Computerized simulation of color appearance
  for dichromats", JOSA A 14(10), 1997; the linear-RGB projections equal
  `Simulator_Brettel1997` in the same file (checked by test).
- Björn Ottosson, "A perceptual color space for image processing" (Oklab),
  2020; the conversion matches `tools/okcolor.py`.
- WCAG 2.2 SC 1.4.1, 1.4.3 and 1.4.6, as listed in
  `specs/REFERENCES_BIBLIOGRAPHY.md`.
- Prior palettes consulted as design leads, not re-read for this change:
  Okabe and Ito, Color Universal Design (2008); Wong, "Points of view: Color
  blindness", Nature Methods 8, 441 (2011); Paul Tol's qualitative schemes;
  Petroff, "Accessible Color Sequences for Data Visualization",
  arXiv:2107.02270; the Modus themes' deuteranopia and tritanopia variants.
