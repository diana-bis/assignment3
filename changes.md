# Assignment 3 change log

## Phase 2 • 2026-12-22

- Run the offline cells in assignment_03.ipynb from the project root or use `python -m deckgen.local --spec tests/fixtures/outline.json`. For the small layout preview use `python -m deckgen.local --spec tests/fixtures/sample.json --preview`. An explicit --output must point to a fresh PPTX path.
- Added the single-save builder, editable layouts, round-trip verification and tests. Preview mode accepts one to three individually validated slides. Full mode applies the brief, registry and catalog checks. These commands accept trusted local paths.
- Reviewed outputs/phase2/review after exporting the generated presentations with Windows PowerPoint, using read-only Open, SaveAs PDF format 32 and Slide.Export PNG. Checked all 3 and 22 rendered slide previews and PDF page counts. Earlier attempts in outputs/phase2 and v2 are superseded.
- Increased diagram numbers to 20 pt. Separated English runs from Hebrew and punctuation to correct reversed identifiers on slides 6, 9, 12 and 15. No visible clipping in the reviewed fixtures. The sample comparison uses an API index because it lacks the complete level data.
- Fixed-size layouts use Arial and Consolas. Dense content and other renderers still need visual review. The sample and full fixture are test material only.

## Phase 1 • 2026-12-22

- Added synthetic courses, a Hebrew brief and a source registry. The pinned course notebooks were checked by section and the official documentation links were opened. The registry records original sources. The example code is new.
- Added offline Pydantic contracts and portable structural schemas. Regenerate with `python -m deckgen.schema` from the project root. Use `validate_outline(raw, *load_inputs())` for cross-file rules, coverage and Python syntax. Review note length via `note_warnings()`.
- The three-slide and 22-slide fixtures are test inputs only. The four local simulations show data handling without running models or agents. Only trusted example modules are executed by `python -m pytest -q`. The final outline must be generated independently from the brief.
- Converted requirements.txt from UTF-16 to UTF-8 preserving the pins. Baseline Python 3.13.3 on Windows. The requirements file records the dependency baseline.

### Original SHA-256 checksums

| File | Digest |
|---|---|
| 4_lab4.ipynb | 21C0C415A8D9B91D0C87F6B0CBECF89A10230057FF3EDE2A8F53F8E80D0695A8 |
| SKILL.md | 0840EAB777A60E433254B3ABA13181B6F648CBFF3821186905290F4E786EC9DA |
| slide_kit.py | 0C152962EC86CDDFFFDBAF1D16BA8F718092A35FBED1CD2E83D7F16D32965457 |
