# Daltonized ports of theme families

`tools/terminal_palette_family.py` ports a theme family to a pure-black OLED
background under the floors that `tools/terminal_palette.py check` enforces.
The family files in `tokens/upstream/` merge every flavor of one family:
Dracula (Dracula Classic and Alucard Classic), Catppuccin (Latte, Frappé,
Macchiato and Mocha), and the adopted OpenPerception palette as its own anchor.

## Prediction record

Recorded 2026-12-20 UTC, before the decisive builds. Six exploratory Dracula
builds preceded it: they passed every check, and the weighted-distance
objective alone let the keyword pink drain to gray (`#9c9c9c`).

- Inputs: `tokens/upstream/{dracula,catppuccin,openperception-oled}.json`;
  thresholds of `tokens/terminal-oled-daltonized.json` plus
  `minAchromatDistance` 0.05 between roles that share a font style.
- Identity criteria, enforced as constraints: every anchor color of Oklab
  chroma 0.05 or more keeps its hue within a band of plus or minus Δ around the
  anchor hue and at least half the anchor chroma; plain text keeps chroma at or
  below the larger of 0.03 and its anchor chroma; roles that share a font style
  keep the anchor's lightness order.
- Procedure: Δ runs through 10, 20, 30 and 45 degrees; the smallest Δ at which
  any of six starts meets every constraint is the result.
- Prediction: Catppuccin is feasible at Δ of 20 or less, since its pastel hues
  spread around the circle; Dracula needs Δ of 30 or more, since pink, purple
  and red share one side of the protan and deutan confusion plane and yellow,
  green and orange the other; the OpenPerception anchor, already searched under
  these floors, is feasible at 10.
- Falsifiers: Dracula feasible at 10, Catppuccin infeasible at 45, or the
  OpenPerception anchor infeasible at 10.
- Diff backgrounds (exploratory, no prediction): least-chroma pairs with and
  without a lightness offset between added and removed, compared by rendered
  previews.
