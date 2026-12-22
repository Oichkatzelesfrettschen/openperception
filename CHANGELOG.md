# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added
- Repository infrastructure (git, .gitignore, .gitattributes)
- MIT License for root project
- README.md with project overview and quick start guide
- CLAUDE.md project memory for AI assistants
- CONTRIBUTING.md with contribution guidelines
- ARCHITECTURE.md documenting component relationships
- ROADMAP.md with project goals and milestones
- .editorconfig for editor consistency
- pyproject.toml with ruff/black configuration
- .clang-format for C code consistency
- GitHub Actions CI/CD workflows (python-tests, lint, c-build)
- docs/KNOWN_ISSUES.md documenting current gaps
- docs/quickstart.md with 5-minute getting started guide
- Validator framework base class (`tools/validators/base.py` -- ValidatorGate ABC)
- GATE-002 CONTRAST validator (`tools/validators/contrast.py`)
- GATE-003 CVD validator (`tools/validators/cvd.py`)
- Tools test suite (`tools/tests/` -- 27 tests)
- `.gitmodules` for submodule tracking (was missing)
- `OPENPERCEPTION_SIBLING_ROOT` names the directory that holds the sibling
  checkouts the Blender showcase reads; `make showcase-inputs-check` reports an
  absent sibling as a skip, and the showcase manifests record paths relative to
  this checkout or to that root
- `.pre-commit-config.yaml` with ruff, black, and standard hooks
- `requirements-dev.txt` for development dependencies
- Daltonization module (`daltonize.py` -- Fidaner and Simple methods)
- CLI fully implemented (`main.py` -- simulate, daltonize, info subcommands)
- OLED terminal palette (`tokens/terminal-oled-daltonized.json`), its checker, search and multi-model sweep (`tools/terminal_palette*.py`), emitted Claude Code, GNOME Console, bat and mod outputs, and a Claude Code recoloring mod (`examples/terminal/claude-code-mod/`)
- Achromat-style floor: same-font-style code roles differ in cube-root luminance
- Daltonized Dracula, Catppuccin, consensus and soft OpenPerception palettes from `tools/terminal_palette_family.py`, with the dichromat-axis explorer and a colour-science cross-check (`docs/terminal-palette-families.md`)
- Dracula diff backgrounds anchored on Dracula green and pink with removed one lightness step darker (`diffSearch` in `tokens/upstream/dracula.json`, `tools/terminal_palette_family.py diff`), and Claude Code success, error and warning colors taken from the Dracula ANSI green, red and yellow
- Default primaryStrong, link and indigo-700 move from #3730A3 to #391DA7, which lifts the default primaryStrong and accentStrong pair from CIEDE2000 7.2 to 10.6 under Brettel 1997 protan (KI-010); GATE-003 tests pin how far the uint8 truncation of the Brettel output moves CIEDE2000 (0.31 at most on the tokens, 0.39 and 0.48 on the experimental palettes); the Sphinx token copies take the current indigo-700 and magenta-700
- Dracula diff backgrounds take the salient diff search: the bands farthest from the terminal in Oklab over every vision model, at least 0.04 chroma and at Oklab lightness at least 0.04 above the background and 0.08, so the removed line band moves from #1a0a20 (Oklab L 0.18) to #4a0a42 (L 0.29); the family builder takes a terminal background, widens its margins when rounded hex misses a floor, and holds per-family build tolerance, a glare cap and a check on every emitted spec
- Catppuccin keeps its 45-degree hue band (T141): the 30-degree palette that a 0.01 build tolerance admits fails the severity sweep (type and plain 0.0991 apart under Brettel tritan at severity 0.9, against 0.10) and moves seven of eight code roles by CIEDE2000 under 2
- Salient diff levels maximize the least salient pair over the word, line and dimmed levels with per-side steps: the Dracula dimmed added band moves from #010d01 (salience 0.141) to #061f03 (0.214); Catppuccin diff backgrounds move from navy and rust to green and mauve; the Dracula+Catppuccin hue-spread hybrid family on #1c1c1e (`tokens/upstream/hybrid-huespread.json`); a warm-started solve over twenty Brettel severities finds no 30-degree Catppuccin near the four-severity palette that passes the sweep, with the 45-degree control accepted at each margin (T144)
- `addedChroma` in a family's `diffSearch` bounds the Oklab chroma of the added diff side under the salient objective; the hue-spread hybrid family takes a grayed green line band (#263025) against a plum one (#67165c), its removed side anchored on Dracula pink, in place of green and mauve
- Dracula added diff backgrounds take ultramarine (#0e1781, #19117b, #04148e) against the pinned mauve removed bands, through `removedFixed`, `addedHue` and `addedBand` in `diffSearch`; `terminal_palette_harmony.py` reports the Ou and Luo two-color harmony of each diff level (T145)

### Research Updates (2026-03-19)
- Updated CVD_RESEARCH_REPORT.md with 2025-2026 findings: simulation accuracy study, gene therapy trial results, NVIDIA daltonization, WCAG 3.0/APCA status
- Created dyslexia visual processing research file (`research/neurodivergence/dyslexia/DYSLEXIA_VISUAL_PROCESSING_RESEARCH.md`)
- Updated colorblindness algorithms compendium with 5 new papers (simulation accuracy, ChromATA, NVIDIA daltonization, DL daltonization, Swin Transformer)
- Updated achromatopsia/BCM compendium with AGTC/MeiraGTx trial results, BGTF-027 Phase 1, treatment window study
- Updated ADHD compendium with retinal fundus biomarker study (95.5-96.9% AUROC), AI detection methods
- Updated cognitive load compendium with multimodal fNIRS+eye-tracking prediction (F1=0.87), intrinsic vs. extraneous load differentiation
- Updated seizure compendium with PSE tool validation framework, PEAT retirement confirmation, platform adoption status
- Added APCA reference and cross-references to papers/ in REFERENCES_BIBLIOGRAPHY.md
- Updated DETECTION_TOOLS.md with 2025-2026 validation research and platform adoption

### Changed
- Enhanced Makefile with test and lint targets
- Updated MASTER_INDEX.md organization and statistics
- Marked CLI subcommands and daltonization as completed in ROADMAP.md
- Updated KNOWN_ISSUES.md to reflect actual examples/ state (8 files, not empty)
- Renamed CVD_RESEARCH_REPORT_2024.md to CVD_RESEARCH_REPORT.md (content covers 2023-2026)
- Added implementation status table to VALIDATORS_FRAMEWORK.md
- Added "SPECIFICATION ONLY" headers to 4 aspirational spec files
- Added "Deferred Items" section to ROADMAP.md with milestone targets
- CI: coverage threshold enforced (--cov-fail-under=70), tools tests added, link check blocking, clang-format blocking
- Pre-commit: added mypy, bandit, conventional-commits hooks
- Fixed pyproject.toml known-first-party (removed non-package "tools")

### Fixed
- Performance issue in simulate.py documented as an intentional design decision
- 7 accuracy debt items resolved (false doc claims corrected)
- GitHub URL placeholders annotated in CHANGELOG

---

## [0.1.0] - 2026-01-15 (Pre-infrastructure)

### Components Present

#### DaltonLens-Python v0.1.6
- Brettel et al. (1997) CVD simulation
- Vienot et al. (1999) fast simulation
- Machado et al. (2009) severity model
- Vischeck reference compatibility
- Color space conversions (sRGB, Linear RGB, LMS)
- Test image generation (RGB spans, Ishihara patterns)

#### libDaltonLens (Public Domain)
- Single-file C implementation
- Brettel and Vienot algorithms
- Zero external dependencies
- SVG filter port

#### Design System
- Color token definitions (JSON, CSS)
- OKLCH color space support
- Five CVD variant stylesheets
- GTK4 demo application

#### Specifications
- UNIFIED_VISUAL_ACCESSIBILITY_SPEC.md
- VALIDATORS_FRAMEWORK.md
- EVIDENCE_MATRIX.md
- 11 additional specification documents

#### Research
- 7 paper compendiums (400+ papers cataloged)
- 5 research domain categories
- CVD, neurodivergence, cognitive load, seizures, visual impairments

#### Tools
- contrast_check.py - WCAG contrast validation
- separation_check.py - CVD color separation
- gen_oklch_tokens.py - OKLCH token generation
- okcolor.py - OKLCH utilities
- devserver.py - Development HTTP server

---

## Version History Notes

This changelog was created as part of repository infrastructure setup. Prior work existed without formal version tracking. The [0.1.0] section documents the state of components that existed before infrastructure was added.

Future versions will follow semantic versioning:
- MAJOR: Breaking API changes
- MINOR: New features, backward compatible
- PATCH: Bug fixes, backward compatible

---

<!-- Update these URLs when repository is published to GitHub -->
[Unreleased]: https://github.com/openperception/openperception/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/openperception/openperception/releases/tag/v0.1.0
