# Daltonized ports of theme families

`tools/terminal_palette_family.py` ports a theme family to a pure-black OLED
background under the floors that `tools/terminal_palette.py check` enforces.
The family files in `tokens/upstream/` record every flavor of one family:
Dracula (Dracula Classic and Alucard Classic), Catppuccin (Latte, Frappé,
Macchiato and Mocha), and the adopted OpenPerception palette as its own anchor.
The anchors merge the dark flavors; the light flavors stay as source data.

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

## Results

Built with Python 3.14, NumPy and scipy 1.18.1, eight SLSQP
starts per identity level and floor form; every family spec passes all 176 checks of
`tools/terminal_palette.py check` (the 167 earlier checks plus the
achromat-style pairs) and the multi-model sweep. The decisive builds ran a
wider procedure than the prediction record names: eight starts in place of
six, chroma ceilings beside the hue bands, and two floor forms.

| Family | Strictest level at which a start converged | Objective (weighted squared distance) | Prediction |
|---|---|---|---|
| OpenPerception, chroma capped at 0.11 | hue band 10°, chroma ceiling 1.5 times anchor | 0.010 | holds (feasible at 10°) |
| Dracula | hue band 30°, ceiling 1.5 times | 0.160 | holds (needs 30° or more) |
| Catppuccin | hue band 45°, ceiling 2.5 times | 0.158 | **not met**: predicted 20° or less; the falsifier (infeasible at 45°) did not fire |
| Consensus of the three | hue band 45°, ceiling 4.0 times | 0.219 | no prediction |

The identity levels widen hue band and chroma ceiling together, strictest
first. The chroma ceiling bounds the full Oklab chroma; an earlier build
bounded only the component along the anchor hue, which let a role 45° off
its anchor reach 1.41 times the ceiling, and a test now holds each committed
spec to its recorded level. The first sweep, with the hue band alone, found
Catppuccin feasible at 30°; adding the chroma ceiling to keep it pastel moved
the strictest converged level to 45° with a 2.5 times ceiling.

A level where no start converges is not shown infeasible: SLSQP is a local
method. Warm starts from the committed palettes, in both floor forms, also
fail to converge at every tighter level tried (Catppuccin at 20° and 30°
with 2.5 times chroma and at 45° with 2.0 times; consensus at 30° with 4.0
times and at 45° with 2.0 and 2.5 times; Dracula at 20°); the nearest miss,
Catppuccin at 30° with 2.5 times, ends with its worst constraint at -0.004.
A proof of infeasibility would need a global method, such as an
interval or semidefinite relaxation of the floors. At that nearest miss, six
constraints tie at the worst scaled value, -0.00428, which marks the elastic
optimum rather than one binding block; the largest identity violation is 0.0004
in unscaled Oklab units. Its role colors differ from the committed 45° colors by
at most 16/255, on string and constant only; rounded to hex, they pass 175 of
176 checks, the one
failure being comment contrast on the added-word diff background (2.9997
against 3), which a diff search for that palette would redo. Catppuccin at
30° is therefore feasible to within numerical tolerance, and the build's
acceptance threshold of 1e-6 rejects it. The warm-start, plane-projection,
diff-chroma and adopted-palette achromat figures in this record are one-off
measurements from scripts outside the tree.

The chroma floor has two forms. The radial form holds the chroma component
along the anchor hue at 0.5 of the anchor's chroma or more. It is linear, so
each SLSQP subproblem stays convex in that block, and it is stricter than the
chroma form, which bounds the full Oklab chroma. Each level tries the radial
form first, then the chroma form, and the spec records the winning form as
`chromaFloor`. Neither form alone converges at every level the other reaches. With the
chroma form alone, Dracula reaches a 30° band at objective 0.160, against 45°
and 0.180 under the radial form, while Catppuccin finds no feasible start at
any level, although the chroma form's feasible set contains the radial
form's. SLSQP linearizes the non-convex floor and misses points that the
radial run reaches. Within the first level and form that converges, the
build keeps the start nearest the anchor; a palette at a looser level can lie
nearer, so the result is the nearest converged palette in that priority
order.

Before the projection, the diff backgrounds reached Oklab chroma 0.191 (mean
0.131) at hue 265°, the sRGB blue-primary corner, because the diff search
took 90 percent of the gamut's chroma and maximized separation. The search
now takes the least chroma that keeps added and removed 0.103 apart under
every model, with each side held to the warm or cool half of the hue circle
its family uses; peaks fall to 0.075 to 0.105.

Dracula takes a second diff rule, recorded as `diffSearch` in
`tokens/upstream/dracula.json`. The search holds added within 30° of Dracula
green and removed within 30° of Dracula pink, the band of the code roles,
before rounding to hex, and removed
sits darker by a fixed Oklab lightness offset: 0.09 on the line and dimmed
levels and 0.07 on the word level. The word level found no pair with added at
lightness 0.310 or 0.300 and finds one at 0.290. Anchored on green and red,
an exploratory grid (hue steps of 2.5°, chroma steps of 0.0025) found no pair
inside the band that keeps 0.103 apart at offsets of 0, 0.03, 0.06 or 0.09,
and at 0.12 only near-gray pairs of chroma 0.005: red and green lie on one
protan and deutan confusion line, so their separation has to come from
lightness. The least-chroma pair at each level, with ties broken toward both
anchor hues, gives line backgrounds #142d18 and #1a0a20 at grid chroma 0.05
(0.050 and 0.048 after rounding to hex), and the spec passes all 176 checks.
The removed line and dimmed colors settle on the purple edge of the pink band,
where the least chroma meets the floor: 29.4° from the pink anchor for dimmed,
and 30.7° for the line color, which rounding to hex moves 0.7° past the band
edge. The removed word color sits 22.5° from the anchor. The offsets record the rendered candidate the
owner picked from three on 2026-12-20; they are a choice, not an optimum. A
consensus rebuild now reads Dracula's removed anchor as pink. The family file's
`claudeStatus` maps Claude Code's success, error, warning and usage-meter
colors to ANSI green, red and yellow, whose pairs the base-hue checks hold to
the separation floor. The check holds ANSI colors to 4.5:1 on black: success
measures 10.2:1, warning 13.0:1 and error #f54f52 6.1:1, below the 7:1 text
floor of the code roles. The family preview of
`tools/terminal_palette_preview.py` also reads the diff anchors, so its
Dracula anchor row now draws removed in pink.

The least-chroma pair left the removed line band at Oklab lightness 0.18
(#1a0a20), which read as near black on an OLED terminal (owner, 2026-12-21).
`diffSearch` now records `"objective": "salient"` and `"minChroma": 0.04`:
the search takes, inside the same hue bands, the pair whose least Oklab
distance from the terminal background over every vision model is largest,
with each band at Oklab lightness at least 0.04 above the background and at
least 0.08, and every code role at 4.5:1 on it (3:1 for the comment). Each
level is an added and removed pair that keeps the separation floor; on each
side the line band stands at least 0.015 less salient than the word band and
the dimmed band at least 0.015 less than the line band. The search maximizes
the least salient pair over the three levels, then the line pair, then the
word pair.

A first version took the most salient word pair and capped both bands of each
lower level under the weaker band of the level above. Green and pink separate
by lightness at these levels, so each level lost the pair's lightness offset
and the dimmed added band fell to #010d01 (salience 0.141, 1.06:1 against
black), near black. The joint search keeps the steps per side and lifts the
least salience to 0.214: on black the line backgrounds are #082404 and
#540e40, the word backgrounds #052a0e and #4e0e50, and the dimmed backgrounds
#061f03 (1.21:1) and #4b0b3d; the spec passes all 176 checks. The adjacent
levels of a side stand 0.017 to 0.022 apart in the worst vision model
(0.020 to 0.081 under the first version). Larger steps buy level separation
with visibility: a step of 0.03 gives 0.022 to 0.044 between levels and a
least salience of 0.173. In green and mauve, the comment role caps band salience near 0.29 at
3:1 (without it, 0.31; without the comment, constant and number floors,
0.36), so brighter bands need lighter low-contrast roles or a lower diff
contrast floor.

Catppuccin takes the same search with green and mauve, the green-plum pair the
owner chose for Dracula, in place of the least-chroma navy and rust: line
#0b2906 and #500f4b, word #062f11 and #520e54, dimmed #0a2103 and #490b44,
least salience 0.223, all 176 checks. Of the Catppuccin removed anchors, red
reaches 0.200, maroon 0.181, and pink and mauve 0.223. The consensus family
keeps its least-chroma diff backgrounds: its family file votes the Dracula
and Catppuccin reds with the OpenPerception navy and maroon bands, predates
the pink and mauve anchors, and its palette stays a negative result.

### An added partner for the mauve band (T145)

The owner read the green and mauve pair as off together (2026-12-22). With
the removed bands pinned at #540e40, #4b0b3d and #4e0e50 (`removedFixed`), the
added side was searched at 5-degree Oklab hue centers around the circle, each
in a 7.5-degree band. Two families keep every band at salience 0.2 or more:
green (135 to 150 degrees) and ultramarine (260 to 275).

| Added hue (Oklab degrees) | Outcome against the pinned mauve |
|---|---|
| 0 to 20, wine | meets the separation floor; dimmed salience 0.147 to 0.149 |
| 25 to 55, rust | meets the separation floor; dimmed salience 0.152 to 0.154 |
| 60 to 115, amber, gold, olive | no dimmed band meets the 0.103 floor; Brettel tritan binds at 80 and 100 |
| 120 to 155, olive green, green | meets every floor; dimmed salience 0.17 to 0.20, at least 0.2 from 135 to 150 |
| 160 to 240, teal, cyan, azure | no dimmed band meets the floor; protan and deutan models bind at 170 to 230 |
| 255, navy | meets the floor; dimmed salience 0.131 |
| 260 to 275, ultramarine | meets every floor; dimmed salience 0.290 to 0.294 |
| 280 to 355, violet, magenta | meets the floor; dimmed salience 0.127 to 0.145 |

Protan and deutan vision drop the red component that sets mauve apart from
blue-green, so teal and azure collapse onto it; tritan vision moves gold
toward pink. Letting the mauve take any lightness within 12.5 degrees of its
hue opens gold, teal, cyan and azure only with the removed line band darkened
to #160716 through #210b1a (salience 0.15 to 0.17), the near-black band the
owner rejected on 2026-12-21. `addedHue` 265 with `addedBand` 7.5 gives line #0e1781, dimmed
#19117b and word #04148e: salience 0.29 to 0.32 over the three levels, all 176 checks, and a sweep
worst of 0.1096 across the twenty-severity models. Blue light carries little
luminance, so ultramarine passes the cap that the comment floor sets on green
and mauve. The costs are measured: the comment role reads 3.11 to 3.31 on the
added bands (3.46 to 3.86 on green), the constant role 4.98 to 5.29 (5.54 to
6.18), adjacent added levels stand 0.011 to 0.015 apart in the worst vision
model, and the achromat sweep puts ultramarine and mauve 0.001 to 0.011 apart
(green 0.035 to 0.059), so in grayscale the + and - markers alone tell the
sides apart. The Modus themes replace green with blue in deuteranopia diffs.

Schloss and Palmer found pair preference and harmony both rise with hue
similarity, and pairs of strongly contrasting hue judged neither; green sits
about 160 degrees from mauve in Oklab hue, ultramarine 62 to 75 by level. The Ou and
Luo model, now `diffHarmony` in `terminal_palette_harmony.py`, scores the line
pairs at -0.95 (green) and -0.86 (ultramarine), a gap of 0.09. Over the 1431
pairs of the paper's 54 stimuli the implementation spans -1.16 to 1.37 against
the published -1.24 to 1.39 (checked outside this repository against the
paper's Table I), a 0.08 shortfall at the low end, and the bands at CIELAB
L* 16 to 18 lie below the stimuli's L* 34 to 80; the model therefore gives no
reliable ranking of the two pairs. Costa and Mazzaferri rated
blues the most pleasant single hues and found base-color effects larger than
hue-contrast effects in pairs. Schnizer, Fuchs and Mayer add adjacent
luminance contrast to categorical palette design, the term on which
ultramarine and mauve, at 1.46:1 and 1.51:1 against black, score near zero.

### Terminal background

`build --background` sets the terminal background and records it in the
spec, and `diff` reads it from the spec: contrast floors, simulated
contrast, the glare cap, ANSI slot 0 and the diff placement follow it. On the dark grays tried (#121212 to #282a36) no
start met the stock floors (text 7:1, separation 0.10); Catppuccin missed by
0.037 at #121212 and 0.085 at #1e1e2e. At text 6.5:1 and separation 0.09,
Dracula and two Dracula+Catppuccin hybrids passed on #1c1c1e, and Catppuccin
missed by 0.025; at 6.0:1 and 0.08 every family passed. The owner kept the
black background (2026-12-21), so no gray spec is tracked.

`tokens/upstream/hybrid-huespread.json` records the hybrid the owner picked
on #1c1c1e before keeping black: each chromatic role from Dracula or
Catppuccin, the choice of the 64 with the widest least hue gap (43.6°, a test
recomputes it), at text 6.5:1 and separation 0.09 with a build tolerance of
0.002. `build --background '#1c1c1e'` reproduces the picked code roles
(45°, ceiling 1.5) and passes all 176 checks, but the sweep reads 0.0899
under Viénot 1999 protan (keyword and comment), a model the build constrains
and the 176 checks omit, against the 0.09 floor, so the spec stays untracked.

The hybrid's diff pair was green and mauve, which clash in normal vision
(owner, 2026-12-22). `addedChroma` in `diffSearch` bounds the added side's
Oklab chroma under the salient objective, sampled from the least in steps of
0.005, so that side can be a gray or a grayed hue. On the hybrid's code roles at
#1c1c1e, with the removed side anchored on Catppuccin red (#ed8696) or Dracula
pink (#ff79c6):

| Added side | Removed anchor | Line pair | Added band to terminal | Band to band, line and word |
|---|---|---|---|---|
| green, chroma 0.08 to 0.09 | red | #103a08, #61154d | 1.32:1 | 1.06:1, 1.06:1 |
| green-gray, 0.025 to 0.04 | pink | #263725, #671460 | 1.34:1 | 1.11:1, 1.02:1 |
| grayer green, 0.015 to 0.025 | pink | #263025, #67165c | 1.24:1 | 1.21:1, 1.11:1 |
| neutral gray, level step 0.008 | pink | #2b2b2b, #631b61 | 1.20:1 | 1.25:1, 1.20:1 |

Every row passes all 176 checks. Level steps of 0.015, 0.0125, 0.010 and 0.008
were tried. With the red anchor, green-gray fails at 0.015 and 0.0125 and
passes at 0.010, and the two grayer sides fail at all four. With the pink
anchor, neutral gray passes at 0.008 alone. For the grayer green, the best
separation of any pair whose added band has salience 0.05 or more is 0.0987
with the red anchor, where Machado protan at 0.8 and 0.9 and the deutan models
bind, and 0.1199 with pink, against a target of 0.0927 that all three stepped
levels must meet. hypothesis: the pink anchor helps because protan and deutan
vision keep the blue in the removed band.

The family file takes the grayer green (owner pick, 2026-12-22): line #263025
and #67165c, word #2b362a and #651367, dimmed #212c21 and #670f54. The least
diff separation in the sweep is 0.0937 over the Machado, Brettel and Viénot
models. The cost is a fainter added band.

### The 30-degree Catppuccin (T141)

A build that accepts a worst scaled constraint of -0.01 reaches Catppuccin at
a 30° hue band with a 2.5 times chroma ceiling (objective 0.146 against 0.158
at 45°), and its rounded hex passes all 176 checks. The multi-model sweep
rejects that palette: type and plain stand 0.0991 apart under Brettel 1997
tritan at severity 0.9, against the 0.10 floor, while the 45° palette holds
0.1013 at its worst sweep point (Machado protan, keyword and function).

The build constrains Brettel at severities 0.25, 0.5, 0.75 and 1.0 with a 3
percent separation margin (target 0.103); the sweep samples twenty
severities. Under Brettel tritan the 30° palette's least code-role
separation is 0.1012 at 0.75, 0.0993 at 0.85, 0.0991 at 0.9 and 0.1011 at
1.0; the 45° palette's is 0.1024, 0.1021, 0.1015 and 0.1023. Both palettes
sit under 0.103 at sampled severities, and both dip between 0.75 and 1.0:
the 30° palette loses about 0.002 to the tolerance and rounding and about
0.002 to the dip, the 45° palette about 0.001 to the dip.

Two builds that constrain all twenty sweep severities, one at the 3 percent
margins and one at the sweep floor itself, accepted no band, 45° included.
The tracked 45° spec scores -0.0035 in the second problem (three of 4587
constraints negative, all from hex rounding of the identity block), so the
solver's starts miss a nearly feasible point and those runs leave open
whether a 30° palette passes the sweep (T144).

A warm start settles the solver question (T144). With all twenty Brettel
severities constrained (the build's Machado set stays at 0.1 to 1.0 in steps
of 0.1) and SLSQP started at a given palette, the tracked 45° spec is
accepted at separation margins of 1, 1.5 and 2 percent, each rebuild reading
a sweep worst of 0.1007 or 0.1008. Started at the 30° palette, the same solve
is accepted at 1 and 1.5 percent (all 176 checks pass) but reads sweep worsts
of 0.0999 (Machado tritan at severity 0.8, green and cyan) and 0.0996 (Viénot
1999, a model the 176 checks omit), and at 2 percent, where the 45°
control is accepted, no 30° start meets the floors (best worst constraint
-0.001). Near the four-severity 30° palette no 30° Catppuccin passes the
sweep; a 30° palette far from it stays unsearched.

Between the two palettes the code roles move by CIEDE2000 (Sharma, Wu and
Dalal 2005) 0.2 to 1.9, except constant at 3.8; the diff line and dimmed
backgrounds are identical, and the word backgrounds move. Constant sits 10°
nearer its Catppuccin anchor at 30° (-30.6° against -40.8°); plain moves
away (25.2° against 17.8°). Rendered side by side under protan, deutan,
tritan and achromat simulation (`terminal_palette_preview.py --spec` with
both specs), the two palettes read alike. hypothesis: a CIEDE2000 difference
under about 2 on glyph strokes is near what a reader resolves, since color
difference thresholds grow as marks shrink (Stone, Szafir and Setlur 2014);
the threshold at terminal glyph size was not measured here.

Catppuccin stays at 45°, and the family file sets no build tolerance, so a
rebuild runs at the default tolerance under which the tracked spec was
built. `buildTolerance` remains for a family that needs it, and a test
holds that a family value decides acceptance. Open: a per-role hue band that
tightens constant alone.

## Decomposition to first principles

Each observer keeps a different set of coordinates of a color. Normal vision
keeps three (Oklab L, a, b). A full protan or deutan dichromat keeps two:
lightness and a blue-yellow opponent axis. A tritan keeps lightness and a
red-teal axis. An achromat keeps lightness alone. Stacking these views gives a
multi-observer embedding of about ten coordinates, which is a 3-dimensional
surface, since every view is a function of the same three cone signals; a
palette passes when every pair of its colors stays at least 0.10 apart in each
view separately.

`tools/terminal_palette_explorer.py axes` measures, at a color, the local
Jacobian of each observer's view with respect to normal Oklab and searches for
the unit direction whose smallest gain over the dichromat observers (Machado
2009, Viénot 1999, Brettel 1997, each deficiency at full severity; the
search and the explorer also hold Viénot 1999 tritan, which DaltonLens leaves
to Brettel 1997, as an extra constraint stricter than the sweep's) is
largest, then the best direction orthogonal to it. At five colors (#7f7f7f,
#cfcfcf, #b0c3c2, #e0a070, #70a0e0) the three axes agree within a few
degrees:

| Axis | Oklab direction | Worst-dichromat gain |
|---|---|---|
| first | lightness | 0.999 to 1.0 |
| second | hue 61° to 65° (orange) against 241° to 245° (azure) | 0.84 to 0.87 |
| third | hue 151° to 155° (green) against 331° to 335° (magenta) | 0.37 to 0.41, lost by deutan |

`survival` holds Oklab lightness 0.80 and chroma 0.10 and turns the hue: the
fraction of chroma the worst dichromat keeps peaks at 0.843 at 65° and 0.842
at 245°, and falls to 0.084 at 0°, 0.073 at 180°, 0.066 at 300°, 0.050 at
120°, 0.030 at 355° and 0.024 at 175°.

Consequences:

- Separation that holds for every dichromat lives in a plane: lightness and
  the orange-azure axis, with the green-magenta axis at less than half
  strength. The adopted OpenPerception palette sits on that plane (keyword
  244°, function 86°, string 52°); its blue and amber follow from the floors,
  and its softened revision keeps the hues and lowers the chroma.
- Dracula's pink (347°), purple (302°), green (148°) and cyan (213°), and
  Catppuccin's mauve (307°), teal (184°) and green (138°), sit near survival
  minima; their ports move those colors by up to 45° and change lightness
  tiers to stay apart.
- The consensus of the three families is a negative result. Its anchors land
  at keyword 310°, type 182° and function 148°, all near survival minima, and
  the projection converges only at the loosest identity level: the
  type role leaves teal for a saturated green (#2aff03, Oklab chroma 0.29),
  the most saturated color of any port, at objective 0.219. Averaging the
  families moves their roles toward the hues dichromats lose; a palette that
  meets every observer in the middle sits on the orange-azure axis instead.
- Lightness carries everything for an achromat. Seven text roles between
  Oklab L 0.67 (7:1 on black) and 0.92 (the glare cap) leave at most 0.042
  between neighbors, below any useful floor; typography supplies the missing
  channel. Keyword bold, type and constant and comment italic leave at most
  four regular roles, which the projection spaces 0.05 apart in gray level.
  The check `achromat-style/{a}~{b}` holds every same-style pair to that
  floor; it applies where bold and italic render (bat, delta, the Claude Code
  recoloring mod), and Claude Code's fixed ANSI code-block slots carry no font
  style.
- The adopted palette predates the achromat-style floor and fails it: held to
  0.05, its same-style pairs type and constant (both regular) differ by 0.006
  in gray level, function and plain by 0.027, and string and number by
  0.034. Its spec leaves the floor unset, so `check` passes it on the 167
  earlier checks alone. The soft revision keeps its hues and passes the floor.

## Independent recomputation

`tools/terminal_palette_crosscheck.py` recomputes each palette's worst
code-role pair with colour-science 0.4.7, using its own Machado 2009 matrices
and Oklab conversion and nothing from the repository's simulation path. Its
Oklab separations match `terminal_palette.py check` to 2e-4 for every palette
and deficiency, with the same worst pair, and a test holds them to that
tolerance. It also reports CAM16-UCS (Li et al. 2017; average surround,
adapting luminance 64/π × 0.2 cd/m², background 20), where the worst
simulated pairs measure ΔE′ 11.5 to 16.4. The two spaces name the same worst
pair in 4 of 15 palette-deficiency cells: CAM16-UCS compresses colorfulness
logarithmically (M′ = ln(1 + 0.0228 M) / 0.0228), so the pair that clears the
Oklab floor by the smallest margin is often not the pair closest in
CAM16-UCS.

| Palette | Protan | Deutan | Tritan | Worst CAM16-UCS ΔE′ |
|---|---|---|---|---|
| OpenPerception OLED Daltonized | 0.1175 | 0.1146 | 0.1132 | 14.05 |
| OpenPerception OLED Daltonized Soft | 0.1140 | 0.1026 | 0.1017 | 11.97 |
| Dracula Daltonized OLED | 0.1040 | 0.1029 | 0.1030 | 12.83 |
| Catppuccin Daltonized OLED | 0.1013 | 0.1041 | 0.1034 | 11.50 |
| Consensus Daltonized OLED | 0.1035 | 0.1035 | 0.1116 | 12.15 |

## Hypercomplex encodings

Hue rotation in the Oklab a-b plane is multiplication of a + ib by a unit
complex number, the first Cayley-Dickson step; the identity bands above are
cones in that plane, written as linear constraints along and across the
anchor direction. Quaternion color (Sangwine 1996; Ell and Sangwine 2007)
gives rotations about the gray axis and a hypercomplex Fourier transform for
images. Encoding the stacked observer coordinates as an octonion or a sedenion
leaves every palette distance unchanged, since each norm in that sequence is
the Euclidean norm of the coordinate vector. Through the octonions, left
multiplication by a unit element is an isometry, so it cannot represent a
dichromat simulation, which is a rank-two projection. Sedenion left
multiplication can be singular (the sedenions have zero divisors), so a unit
sedenion can collapse a direction; such a map is a linear map that a matrix
writes directly. The encodings add notation to the palette problem and no
discriminating power.

## Contrast metrics

WCAG 2 contrast remains the contrast metric. APCA (Advanced Perceptual
Contrast Algorithm) would add polarity awareness for light text on black, and
its license (Myndex/apca-w3, commit 6c5c066) grants use for WCAG web content
only and calls other implementations a breach, so the terminal checker does not
implement it.

## Libraries

| Library | Role here |
|---|---|
| DaltonLens-Python (vendored) | Machado 2009, Brettel 1997 and Viénot 1999 simulators for check, sweep, search and preview |
| NumPy | vectorized simulation and Oklab arithmetic |
| scipy.optimize (SLSQP) | constrained projection in `terminal_palette_family.py build`; development dependency |
| Pillow | preview rendering |
| colour-science 0.4.7 | `terminal_palette_crosscheck.py`: independent recomputation and CAM16-UCS distances; optional, its test skips without it |

## Prior work

- Brettel, Viénot and Mollon (1997), JOSA A 14(10), doi:10.1364/josaa.14.002647: the half-plane dichromat projection.
- Viénot, Brettel and Mollon (1999), Color Research and Application 24(4), doi:10.1002/(sici)1520-6378(199908)24:4<243::aid-col5>3.0.co;2-3: the single-plane protan and deutan simulation.
- Machado, Oliveira and Fernandes (2009), IEEE TVCG 15(6), doi:10.1109/tvcg.2009.113: severity-graded simulation.
- Sharma, Wu and Dalal (2005), Color Research and Application 30(1), doi:10.1002/col.20070: CIEDE2000 test pairs.
- Li et al. (2017), Color Research and Application, doi:10.1002/col.22131: CAM16-UCS.
- Nuñez, Anderton and Renslow (2018), PLoS ONE, doi:10.1371/journal.pone.0199239: cividis, a colormap optimized for dichromats.
- Crameri, Shephard and Heron (2020), Nature Communications, doi:10.1038/s41467-020-19160-7: perceptual uniformity and CVD readability in scientific color use.
- Petroff (2021), arXiv:2107.02270: categorical color cycles optimized for CVD separation and rated by a crowd for appeal.
- Ou and Luo (2006), Color Research and Application, doi:10.1002/col.20208: a two-color harmony model.
- Piepenbrock, Mayr, Mund and Buchner (2013), Ergonomics, doi:10.1080/00140139.2013.790485: legibility advantage of dark text on light backgrounds, the cost a dark theme accepts.
- Sangwine (1996), Electronics Letters, doi:10.1049/el:19961331, and Ell and Sangwine (2007), IEEE TIP, doi:10.1109/tip.2006.884955: quaternion and hypercomplex color.
- Okabe and Ito (2008), "Color Universal Design", a web publication without an OpenAlex record.
- Stone, Szafir and Setlur (2014), Color and Imaging Conference, doi:10.2352/cic.2014.22.1.art00045, and Szafir (2017), IEEE TVCG, doi:10.1109/tvcg.2017.2744359: color difference thresholds that grow as marks shrink.
- Gramazio, Laidlaw and Schloss (2016), IEEE TVCG, doi:10.1109/tvcg.2016.2598918: discriminable and preferable categorical palettes.
- Lin, Fortuna, Kulkarni, Stone and Heer (2013), Computer Graphics Forum, doi:10.1111/cgf.12127: semantically resonant colors.
- Schloss and Palmer (2011, online 2010), Attention, Perception and Psychophysics, doi:10.3758/s13414-010-0027-0: pair preference, harmony and hue similarity.
- Costa and Mazzaferri (2026), Psychology of Aesthetics, Creativity, and the Arts, doi:10.1037/aca0000911: evaluations and visual evoked potentials for single and combined colors.
- Schnizer, Fuchs and Mayer (2026), Mensch und Computer, doi:10.1145/3820253.3831377: adjacency-aware categorical palettes.
- Stavrou (2021), protesilaos.com/codelog/2021-02-25-modus-themes-diffs-deuteranopia, read 2026-12-22: the Modus themes option that replaces green with blue in diff buffers for deuteranopia.
- Sarkar (2015), PPIG, OpenAlex W2891983174 (no DOI); Beelders and du Plessis (2015), Journal of Eye Movement Research, doi:10.16910/jemr.9.1.1; Hannebauer, Hesenius and Gruhn (2018), Empirical Software Engineering, doi:10.1007/s10664-017-9579-0: measured effects of syntax coloring on reading and comprehension.

OpenAlex resolved each DOI above on 2026-12-20, the five entries before this line on 2026-12-21, and the Schloss and Palmer, Costa and Mazzaferri, and Schnizer, Fuchs and Mayer entries on 2026-12-22.

## Reproduce

```sh
python3 tools/terminal_palette_family.py build --family tokens/upstream/dracula.json --out tokens/terminal-dracula-daltonized.json
python3 tools/terminal_palette_family.py consensus --family tokens/upstream/dracula.json tokens/upstream/catppuccin.json tokens/upstream/openperception-oled.json --out tokens/upstream/consensus.json
python3 tools/terminal_palette_family.py diff --family tokens/upstream/dracula.json --spec tokens/terminal-dracula-daltonized.json --out tokens/terminal-dracula-daltonized.json
python3 tools/terminal_palette.py --spec tokens/terminal-dracula-daltonized.json check
python3 tools/terminal_palette_explorer.py axes --color "#7f7f7f"
python3 tools/terminal_palette_preview.py --family tokens/upstream/dracula.json --spec tokens/terminal-dracula-daltonized.json --out preview.png
```

SLSQP coordinates move with the floating-point environment, so a rebuild on
another host can return different hex values that pass the same floors; the
committed specs are the record, and the tests hold them to the floors.

## Review conjectures tested

- Two-dimensional packing. Hypothesis: with the green-magenta axis at less
  than half strength, an 8-role palette is a packing of disks of radius 0.05
  in the plane of lightness and the 63° chroma component. Projected onto that
  plane, the committed specs keep their closest pairs 0.107 (adopted), 0.098
  (soft), 0.033 (Dracula, keyword and function), 0.045 (Catppuccin) and 0.034
  (consensus) apart, so four of five palettes keep a pair closer than 0.10 in
  that plane and separate it through the third axis; the hypothesis fails.
- Radial floor blocking tighter levels. Hypothesis: the radial chroma floor
  excludes feasible tighter levels. Confirmed for Dracula (30° in place of
  45°) and refuted for Catppuccin, which leads to the two-form search above.

## Open items

The second review (a free OpenCode reader on head a44f6ca) left these open,
each true and outside the fixes made:

- The identity test reads the code roles alone; the ANSI-only colors (red,
  pink, teal and the like) meet the same band and ceiling in the optimizer
  and carry no record that a test reads.
- The consensus vote takes slot 1 from the first dark flavor's ANSI red in
  place of the merged red; a rebuild changes the consensus anchors.
- `worstConstraint` in `bandsTried` is the best margin any start reached at
  that level and form, not the chosen start's; the chosen start meets every
  constraint to 1e-6.
- The family outputs have no Make target; pytest holds them to the emitter.
- `tokens/upstream/consensus.json` predates the pink diff anchor of Dracula
  and still records red; rerunning `consensus` changes the consensus removed
  anchor and, through a rebuild, the consensus diff backgrounds.
- Unprobed conjectures: the worst pair may differ per observer model; two
  roles may collapse together on a diff background, where `check` tests each
  role against the background alone; the Claude Code ANSI group carries no
  font style and no achromat floor; the achromat-style metric (cube-root
  luminance) and the sweep's achromat model (Oklab L) may rank pairs
  differently; the three Oklab implementations may drift apart; the level
  order by summed index leaves incomparable levels unordered.
