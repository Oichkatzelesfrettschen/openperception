# Terminal palette: falsification across color-vision models

The terminal palette in `tokens/terminal-oled-daltonized.json` passed its
first check under one simulator, Machado 2009 at full severity. This record
tests the claim "every role pair stays at least 0.10 apart in Oklab for every
color-vision type" against more models, partial severities, contrast under
simulation and syntax colors on diff backgrounds. It also runs the repository's
GATE-003 pairs through simulation.

## Prediction (written before the run)

```text
Falsification prediction record, 2026-12-20T02:19:39.159Z (written before the run)
Claim under test: every color group in tokens/terminal-oled-daltonized.json keeps min pairwise Oklab distance >= 0.10 for every color vision type.
Inputs: code-roles (8), claude-ansi-roles (6 + fg), base-hues (6), diff added~removed; simulators from algorithms/DaltonLens-Python.
Predictions:
 P1 Machado 2009 protan/deutan/tritan, severity 0.1..1.0: min >= 0.10 everywhere, worst at severity 1.0 (falsified if any severity < 1.0 is lower than severity 1.0, or any value < 0.10).
 P2 Vienot 1999 protan/deutan: min >= 0.10 (uncertain, +-0.01; falsified below 0.10).
 P3 Brettel 1997 protan/deutan/tritan: protan/deutan >= 0.10; tritan uncertain, predicted 0.07..0.12 (falsified for the claim if < 0.10).
 P4 Achromatopsia (BT.709 luminance only): FAIL predicted, min distance < 0.03 for code roles (string vs number lightness 0.705 vs 0.685); color alone cannot separate roles, redundancy must.
 P5 Blue-cone monochromacy: FAIL predicted, < 0.05.
 P6 Contrast floors hold under every simulation (luminance is nearly preserved by dichromat models): text roles stay >= 7:1 within 10%.
```

## Method

- Simulators: `algorithms/DaltonLens-Python`: Machado 2009 at severities 0.05 to 1.0 in steps of 0.05, Brettel 1997 at the same steps, Viénot 1999 at 1.0 (protan and deutan; the sweep omits its tritan, which DaltonLens leaves to Brettel 1997), plus the repository's `Simulator_Achromat` and `Simulator_BCM`.
- Precision: float throughout, through each simulator's linear-RGB method. A first pass through the uint8 `simulate_cvd` path shifted values by up to 0.003, and these tables replace it.
- Groups: the eight code roles; Claude Code's six ANSI code-block roles plus the foreground; the six base ANSI hues; the added and removed diff backgrounds.

## Results for the first palette (searched under Machado 2009 alone)

| Model | Protan | Deutan | Tritan |
|---|---|---|---|
| Machado 2009, worst severity | 0.110 (0.7) | 0.110 (1.0) | 0.106 (0.45) |
| Brettel 1997, worst severity | 0.109 (1.0) | 0.106 (1.0) | **0.092** (1.0) |
| Viénot 1999 | 0.113 | 0.109 | 0.093, outside the model's scope |

- **The blue-yellow (tritan) claim fails** under Brettel 1997, the tritan reference in DaltonLens. The pairs are function~constant and green~yellow (ANSI 3 and 2), at 0.092 against a 0.10 floor.
- **Separation is not monotonic in severity.** Machado tritan reaches its minimum at severity 0.45 (0.106), below the full-severity value (0.110). A check at severity 1.0 alone misses this.
- **Text contrast fails under protan simulation.** Long-wavelength roles lose luminance for protan viewers: string #e88224 falls to 6.37:1 (Machado), and number #bf7ec7 falls to 6.10:1 (Brettel). The floor is 7:1.
- **Syntax colors on diff backgrounds** fall below 4.5:1 on the word-level backgrounds: number at 3.50:1, string at 3.81:1, comment at 2.49:1. The first check tested the foreground alone. delta and Claude Code draw syntax colors on these backgrounds.
- **The dimmed diff backgrounds** (diffAddedDimmed~diffRemovedDimmed) sit at 0.083 to 0.100 across the models.
- **Achromatopsia fails, as predicted, and the cause is structural.** At 7:1 on black a role needs Y ≥ 0.30, or Oklab L ≥ 0.67, and the 18:1 glare cap holds Y ≤ 0.85, or L ≤ 0.95. Seven text roles in an L range of 0.28 leave at most 0.046 between neighbors, so no palette under these thresholds reaches 0.10 on lightness alone. Bold on keywords and italic on comments are the only cues that do not depend on hue.
- **Blue-cone monochromacy passes (0.122), and the prediction of failure was wrong.** `Simulator_BCM` has rank 2 and keeps luminance and the S-cone signal. A pair inside sRGB that differs only along L/M at equal luminance and S (0.217 apart for normal vision) collapses to 1e-6. The palette's roles differ in luminance and in S, which explains the pass. The repository added this model, and no human-observer data in this repository calibrate it.

## GATE-003 runs without simulation

`specs/VALIDATORS_FRAMEWORK.md` defines the GATE-003 rule as CIEDE2000 between Brettel 1997 simulated colors: at least 10 for protan and deutan, at least 8 for tritan. `tools/validators/cvd.py` computes Oklab distance between each variant's unsimulated colors. The CIEDE2000 implementation used here matches the Sharma, Wu and Dalal (2005) test pairs to 1e-4. The spec's rule, applied to each variant under its own deficiency, as the gate's `simulated_de2000` measures it once the simulated check lands (8-bit Brettel output):

| Pair | Gate today (unsimulated Oklab) | Spec rule (Brettel CIEDE2000) |
|---|---|---|
| protan/primary-vs-accent and protan/danger-vs-ally | 0.265 PASS | 9.0, below 10 |
| tritan/interactable-vs-disabled | 0.204 PASS | 13.4, passes 8 |
| deutan, lowest pair (primary-vs-accent) | 0.247 PASS | 17.6, passes 10 |
| default/primary-vs-accent (no variant applies) | 0.251 PASS | 7.2 under protan |

Under the spec's rule, only the protan variant's primary and accent pair fails. Applying the Oklab floor of 0.15 to simulated colors, a rule neither file states, would also flag tritan interactable-vs-disabled (0.114). The gate passes the protan variant, which fails for the viewers it serves. The fix lands separately: the gate gains the simulated check, and the protan primaryStrong moves to #281F97.

## Changes to `tools/terminal_palette.py check`

- Brettel 1997 protan, deutan and tritan join the vision modes. The embedded constants are the linear-RGB forms of the DaltonLens values, and a test holds them equal.
- Each role's contrast is checked again under every dichromat simulation.
- Every code role is checked on every diff background: text roles at 4.5:1 or more, dim roles at 3:1 or more (`minDiffDimContrast`).
- The added~removed separation is checked at the line, dimmed and word levels.

With these checks the first palette fails 19 of 167.

## Adopted palette (exploratory search, then the check)

A seeded hill climb in OKLCH (`tools/terminal_palette_search.py`) maximizes the worst separation over every model and severity above. Its constraints are 7:1 text contrast, normal and simulated; 4.5:1 for dim roles, normal and simulated; the 18:1 glare cap; a neutral plain color; and 4.5:1 for ANSI blue. Diff backgrounds come from a grid over hue pairs at fixed lightness.

| Role | First palette | Adopted palette |
|---|---|---|
| keyword (bold) | #75c6ff | #48b1ff |
| type | #40f9fe | #6efdff |
| function | #f3e205 | #fabf00 |
| string | #e88224 | #ed8b4b |
| number | #bf7ec7 | #a792b1 |
| constant | #aee2a6 | #dfeea0 |
| comment (italic) | #7e7b79 | #747870 |
| plain / foreground | #b2b3af | #b0c3c2 |
| ANSI blue | #4674fd | #6773b6 |
| diff added / dimmed / word | #092f52 / #0a2036 / #064172 | #030e76 / #010858 / #04138e |
| diff removed / dimmed / word | #4a2003 / #321707 / #672d00 | #4c080b / #380406 / #5d0b0f |

The owner adopted the candidate, and it is now the committed spec. It passes all 167 checks (worst separation 0.113). In the float sweep its worst value is 0.113 across Machado, Brettel and Viénot at every severity, and 0.125 under BCM. Achromatopsia stays at 0.005, for the structural reason above.

## Open items

- Claude Code interface accents (`claudeUi`) carry no separation check.
- Claude Code draws its own diff view with Monokai Extended syntax colors under a dark theme base. Those colors are fixed in Claude Code, and `check` does not cover them. On the adopted backgrounds, Monokai's keyword pink #f92672 measures 4.18:1 on diffAdded and 3.73:1 on diffAddedWord, falling to 2.41:1 and 2.04:1 under Machado protan; its comment #75715e measures 2.82 to 3.64:1. On the first palette's backgrounds the keyword measured 3.60:1 on diffAdded (2.34:1 under protan), so the adopted backgrounds raise it. With the `dark-ansi` base, Claude Code draws diffs from the terminal's ANSI palette, which `check` covers; that base gives up the dark-daltonized interface colors.
- The achromatopsia bound holds while every role is a text role at 7:1. Separation beyond 0.10 would need a font cue on more roles or a lower contrast floor for some of them.
- The simulators are models; no observer study in this repository confirms any of these thresholds.
