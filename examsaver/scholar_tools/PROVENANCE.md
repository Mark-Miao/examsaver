# Provenance and relicense record

These modules are derived from the Scholarime project in the sibling `scholarime/` directory.

- Source repository: local `scholarime/` checkout
- Source commit: `542e35b` (“Add research verification, screening, and figure workflows”)
- Source files:
  - `scholarime/scripts/symbolic_derive.py`
  - `scholarime/scripts/scholarly_chart.py`
- Original license: CC BY-NC-SA 4.0
- New license for this copy: AGPL-3.0-only
- Relicensed by: the copyright holder of the original modules, with explicit permission, on 2026-11-28.

Only the files above were copied. The following Scholarime material was **not** copied because it is third-party non-commercial material or unrelated to this stage:

- `scholarly_screening.py` and `vendor/academic_research_skills/` (CC BY-NC 4.0)
- `references/less-ai-tone/` (CC BY-NC 4.0)
- `assets/citation-styles/` (CC BY-SA 3.0)
- `vendor/nature_skills/` (Apache-2.0) — not needed by the two copied modules
- `vendor/citeverify/` (MIT) — not needed by the two copied modules

The copied modules depend on standard-library packages and on Pillow/SymPy at runtime; no third-party source code was copied into them.

The original Scholarime project remains under its own CC BY-NC-SA 4.0 license. This AGPL copy is maintained separately; do not import this package back into the NC project.
