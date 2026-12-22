# Assignment 3 change log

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
