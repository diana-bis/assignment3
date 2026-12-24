# Assignment 3 change log

## Phase 5B - Archived generation and offline inspection

- Copied the ten output files and eleven reports of run `d385104ab85a4fc19314663fedf7d08a` into [original outputs](outputs/phase5b/original/) and [original reports](reports/phase5b/original/). All 21 SHA-256 values match the pre-review inventory. [Checksums](reports/phase5b/original.sha256) use repository-relative paths. Git preserves the archived bytes. Historical paths inside the records still describe the source run.
- Appended an offline evidence reader after the corrected rebuild in [the notebook](assignment_03.ipynb). It reads the saved trace and reports, checks hashes and displays the original build result separately from the controller verdict. The original run used one repair for slides 3 and 22. No new generation was needed.
- Added [installation and execution instructions](README.md). The existing Level 1 demonstration already shows the decorated tool, message types and call ID check. The README explains how they fit together. The reviewed specification, presentation and PDF are unchanged.

## Phase 5B - Offline educational revision

The original Gemini run `d385104ab85a4fc19314663fedf7d08a` remains unchanged. Its presentation passed independent validation and its controller stopped at the request limit. The corrected teaching edition is a separate offline revision.

- Updated the Hebrew outline and speaker notes in `outputs/phase5b/corrected/outline.json`. Slides 1-6 distinguish alternative implementations and tool proposals from execution. Slides 7-15 explain actual routing, middleware, planning and temporary file handling. Slides 16-21 compare the implementations and describe the original run. Slide 22 maps eleven Hebrew labels to registered sources.
- Kept the four tested Python examples intact. The existing builder now renders 17-point code and bibliography hyperlinks before its single save in reviewed mode. The standard notebook and preview paths retain their defaults.
- Moved the shared Skill check into the offline validator to avoid importing Gemini configuration. The rebuild command reads the corrected outline and project inputs. It never edits a saved presentation.

From the repository root with the project environment active, run the following command with a fresh destination.

```powershell
python -m scripts.reviewed_deck outputs/development/reviewed-rebuild
```

The result is `presentation.pptx` in that directory. Existing files are protected against overwrite. No notebook execution, API key or network is needed. Run `python -m pytest -q tests/test_reviewed_deck.py` to compare the rebuilt slides, relationships and notes against the corrected edition. The reviewed PDF remains applicable because the rebuilt content, formatting and link targets match its source.

## Phase 5A - Real Gemini structured generation

The optional notebook pilot uses LangChain and Gemini 3.5 Flash-Lite. Each manual test sends at most one request. Run All skips the live pilot. The saved successful output came from a manual run. The two-slide preview uses the existing slide contract and leaves full-deck requirements unchanged.

| HTTP 200 attempt | Requests | Retries | Input / output / total tokens | Evidence |
| --- | --- | --- | --- | --- |
| Rejected by Pydantic | 1 | 0 | 104 / 336 / 440 | [Response](reports/phase5a/e5844db2a85d44d9b215b77eecac01a5/response.txt) and [report](reports/phase5a/e5844db2a85d44d9b215b77eecac01a5/summary.json) |
| Passed schema and content checks | 1 | 0 | 193 / 307 / 500 | [Response](reports/phase5a/4591e4b1f4bc442bbddcd842180aff3d/response.txt) and [report](reports/phase5a/4591e4b1f4bc442bbddcd842180aff3d/summary.json) |

The first response used bare course IDs in slide 2, bullets 2 and 3. Each bullet must contain Hebrew. The revised prompt gives a valid mixed-language example. The later manual run passed with the original validation rule. These were separate generations. Two other requests returned HTTP 503 with no reported token usage.

The archive preserves the original responses and summaries byte for byte. Paths printed by the notebook and stored in the summaries refer to the original local development runs. Use the links above after cloning. The local preview JSON is derived from the successful response.

## Phase 4 • 2026-12-22

- Preserved all 32 notebook cells and their outputs. Appended eight cells demonstrating the scripted presentation run. Use Run All for the repair example or run `python -m pytest -q` for the complete offline checks.
- The new four-levels-he-deck Skill and restricted presentation controller use the Phase 3 attempt evaluator and the single-agent factory. Each run exposes only staged public inputs and the Skill. Only host tools write drafts or presentations. The scripted model assembles teaching units from local rules and current inputs without reading the fixture outline. It can repair a diagnosed course-answer mismatch. Other unsupported feedback remains unresolved.
- The [notebook run](reports/b2849cafa1c246c2b4b6159345c9c3be/summary.json) used seven scripted requests. Attempt 0 intentionally omitted the prerequisites on s5. Attempt 1 corrected the answer, built the [22-slide presentation](outputs/b2849cafa1c246c2b4b6159345c9c3be/1/presentation.pptx) and passed independent checks. See its [tool trace](reports/b2849cafa1c246c2b4b6159345c9c3be/trace.jsonl).
- Exported the generated deck and the refreshed Phase 3.5 fixture previews in outputs/phase4/previews via read-only PowerPoint Open and SaveAs PDF (32). Reviewed the rendered deck and updated code slides. No visible clipping or PowerPoint text-bound overruns were observed. The previews are offline examples, separate from final submission files.
- Running earlier cells also regenerated Phase 2 examples and Phase 3 evidence under fresh IDs. All 114 tests passed. No provider calls were made.

## Phase 3.5 • 2026-12-22

- Appended 15 cells to assignment_03.ipynb and saved the measured outputs of the new demonstrations. Removing those cells reproduces the original notebook SHA-256 digest fff3c60588fa632a640d93d515f6c5156b4ac42080450bdc14488ea95b6c2445.
- Replaced the Phase 1 simulations in data/examples and synchronized both slide fixtures. The actual local frameworks run with a deterministic BaseChatModel at levels 1, 3 and 4. Level 2 uses conditional LangGraph routing without a model. All examples share the same catalog tool.
- Added deckgen/course.py for the tool, scripted model, graph and middleware. The factory in deckgen/agent.py uses an isolated virtual filesystem, explicit planning middleware and a single Deep Agent. The course-lookup Skill is specific to this demonstration. The answer file is read back before the temporary directory is removed.
- Run All shows the CS201 and CS999 traces and compares the four results. Run `python -m pytest -q` for additional cases including CS101, CS301 and a modified Skill rule. All 100 tests passed. Existing Phase 2 PDF previews predate the changed code fixtures.

## Phase 3 • 2026-12-22

- Appended four English notebook cells after the original eleven. Run the notebook in order or call `deckgen.demos.demonstrate()` from the project environment. Run the tests with `python -m pytest -q`.
- Added independent saved-package inspection, per-slide diagnostics and separate review warnings for density, long lines and note length. Font, alignment and layout checks follow the Phase 2 templates. Rendered review is still needed to detect clipping.
- Use `workflow.run_from_file(run_dir, relative_spec, output_name)` for external filenames. The host controls the run directory, output root and repair policy. Keep the low-level builder and CLI for trusted local paths. The builder also rejects traversal directly.
- Attempt 0 is the initial build. Attempts 1 and 2 are the only permitted repairs. Each attempt freezes its JSON and any generated deck under outputs/<run_id>/<attempt> for archived runs. Run All now writes to outputs/development/<run_id>/<attempt> and reports/development/<run_id> with fresh IDs. The corresponding reports directory retains checks.json and the run summary. Never publish a failed attempt.
- The graph demonstration deliberately changes the level tags of three slides in the test fixture. Only this exercise uses the known-good fixture to restore the affected coverage. The other cases replace an unsafe filename and reset a title offset. The controller does not invoke a model or execute outline code.

| Exercise | Original defect | Evidence |
|---|---|---|
| Missing level | No graph coverage in a 22-slide outline | [Report](reports/62635ce3adb547408aa9d40544b7fe20/summary.json) |
| Path traversal | ../outside.pptx rejected before rendering | [Report](reports/7ec09c8a3ea44c84a4f8235d2888ef9c/summary.json) |
| Outside slide | First title shifted 100 pt to the right | [Report](reports/5456efc240dd4ea1a47740f5760e340f/summary.json) |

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
