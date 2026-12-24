# Educational Presentation Generator using Deep Agents and Skills

Planning baseline for assignment 3, based on the six-page Hebrew brief and the local Lab 4 files. Only this plan is in scope today. All paths and tests below describe future work unless explicitly marked as observed.

## What the system must demonstrate

Generate a Hebrew teaching deck from a short brief. Use the University Course Assistant and the same local catalog throughout to teach four levels of abstraction. The assessed work includes how the deck was generated, checked, corrected and reproduced. A reviewer must be able to rebuild the submitted outline without credentials or network access.

## Lab 4 findings

The notebook demonstrates three separate configurations in sequence. The researcher uses ChatOpenAI, Serper, a planning tool and a virtual filesystem rooted at sandbox to write charging.md. A lead delegates comparisons to vehicle-researcher and writes fleet.md. A presenter delegates that file to slide-maker, which has access to /skills/ and a LangChain @tool named create_slide. The notebook inspects message tool calls. Those calls alone do not establish successful file creation.

| Component | Keep or adapt | Replace |
|---|---|---|
| 4_lab4.ipynb | Explicit model, create_deep_agent, virtual paths, tool annotations and event inspection | OpenAI, Serper, EV research, delegation chain and raw message printing |
| SKILL.md | YAML name and description for discovery, full instructions read on demand | fleet-slide requires one slide, three points, a winner and runner-up. Write a separate teaching Skill. |
| slide_kit.py | Widescreen geometry, blank layouts, named palette, shape and text helper patterns with attribution | build_slide creates and saves a new Presentation each call. Reusing a filename overwrites it. It slices points to three, assumes a logo under sandbox, and lacks notes, RTL and verification. |

Observed on main in the assignment3 Git root. The three originals are at root. The expected sandbox tree is absent. assignment_03.ipynb is an untracked zero-byte placeholder. .env.example has an existing modification. Preserve both until their respective phases. Git ignores .env and .venv. Keep outputs/ and reports/ out of .gitignore. Select release files explicitly. The initial installation smoke test created outputs/local_test.pptx. This disposable file is not an input or a submission requirement.

## Proposed layout

Use the current assignment3 directory as the working root. Confirm packaging with the instructor because PDF §10–12 describes an assignment3 subdirectory inside a submission repository. Avoid moving the originals or nesting the project until that distinction is settled.

~~~
assignment3/
  4_lab4.ipynb   SKILL.md   slide_kit.py        preserved references
  assignment_03.ipynb                          documented full run
  IMPLEMENTATION_PLAN.md   README.md   changes.md
  requirements.txt   .env.example   .gitignore
  data/
    brief.json   sources.json   courses.json   examples/
  workspace/
    skills/four-levels-he-deck/SKILL.md
    inputs/                                    staged public data only
    runs/<run_id>/<attempt>/outline.json       generated draft
  deckgen/
    __init__.py   schema.py   paths.py   catalog.py
    builder.py   layouts.py   validate.py   local.py
    agent.py   tools.py   workflow.py   trace.py
  tests/
    fixtures/   test_schema.py   test_catalog.py   test_paths.py
    test_builder.py   test_validation.py   test_workflow.py
  outputs/<run_id>/<attempt>/                  frozen spec and PPTX
  reports/<run_id>/<attempt>/                  checks, changes and events
  outputs/final/
    outline.json   presentation.pptx   presentation.pdf
  reports/final/
    trace.jsonl   rounds/   visual_review.md   manifest.json
~~~

Keep .env local. Later ignore staged inputs and workspace runs specifically, keeping the Skill tracked. The controller alone promotes reviewed artifacts and copies all round reports, including failures. Record input versions, hashes, font names, renderer and model ID in the manifest. Never expose the repository root to the agent.

## Teaching plan and data contract

Target 22 slides. This is a coverage budget for validation and prompting. The agent must author the actual outline during the run.

| Slots | Purpose |
|---|---|
| 1–3 | Title, learning objectives and an architecture diagram showing the shared question, catalog and execution boundary |
| 4–6 | Building blocks. Explain ChatOpenAI as taught, messages, @tool, model response versus tool execution by the host. Show the Gemini adaptation separately. |
| 7–9 | StateGraph. Trace State, nodes, edges, routing for missing courses and state updates. |
| 10–12 | create_agent. Follow the model and tool loop and demonstrate one middleware or memory example. |
| 13–15 | create_deep_agent. Show planning, files, Skill access and when delegation might help. Extend the same lookup into a study guide. |
| 16–17 | Comparison table and selection exercise. Explain what each layer saves, remaining responsibilities and when a simpler solution suffices. |
| 18–20 | Custom Skill, actual generation process and validation with a documented failure and response |
| 21–22 | Takeaways and readable references |

Each level needs at least three substantive slides covering mechanism and API, code with input, and expected result with a limitation and suitable use. Exclude section dividers. Explain each transition. Higher abstraction alone gives no quality guarantee.

Proposed example question in Hebrew is “מהן דרישות הקדם של CS201?” Use synthetic records with stable IDs, Hebrew names, credits and prerequisite IDs. Resolve the expected answer from the same JSON in every example. Include unknown ID and no-prerequisite cases. Reject duplicate IDs and dangling references.

- brief.json supplies audience, goals, shared scenario, Hebrew, slide target and allowed source IDs.
- sources.json records id, title, URL, type and actual check date. Include provenance for original, adapted and newly written material. Review Labs 1–4 at the PDF-linked course revision f940128bf4bd671159a85ff9cdecb18faebbe300 and the official documentation linked in §12. Preserve applicable attribution and licenses. Stage concise verified excerpts for offline use.
- outline.json contains a schema version and ordered slides. Require unique id, title, level or topic, type, structured content, speaker notes and source_ids. Include explicit coverage roles and transitions. Require code, prior dependencies, input, expected output and measured or illustrative status for code examples. Use approximately 20–60 explanatory Hebrew words per content slide. Flag length exceptions for review.
- Parse with Pydantic, reject unknown fields and placeholders, validate source membership against the brief and registry. Parse Python with ast and run reviewed local examples against fixtures. Match displayed local snippets to tested examples. Never execute arbitrary generated Python. Mark unexecuted model results illustrative.

## Implementation phases and acceptance tests

### 1. Establish offline inputs and contracts

Populate the catalog, brief, sources and reviewed snippets. Create a small layout fixture and an independent full test fixture. Keep fixtures out of agent inputs. Record baseline package versions and original file hashes.

**Pass when** tests accept 20, 22 and 24 valid slides and reject 19, 25, duplicate IDs, unknown sources, empty notes, placeholders, invalid Python, missing transitions and incomplete level coverage. Confirm catalog tests return the same facts across all four examples. A three-slide sample can exercise rendering only and must fail final coverage.

### 2. Build locally and verify the saved file

Implement one pure Python entry point shared by local mode and the future tool. Validate first, create one Presentation, append via add_slide, write notes, save once to a fresh attempt path and reopen. Start with the small fixture. Use 16:9, restrained navy and teal accents, consistent margins and numbered slides. Provide explanation, code with result, diagram and comparison layouts. Proposed minimum sizes are 30 pt titles, 20 pt body, 16 pt code and table text, 14 pt references. Prefer shorter content over shrinking type.

**Pass when** a fresh process without an API key builds the small sample and full fixture. Compare actual slide count, order, titles, visible content and speaker notes to the spec after reopening. Fail missing, corrupt, mismatched or overwritten artifacts. Compare semantics across rebuilds since ZIP metadata may differ.

### 3. Validate layout, paths and correction offline

Check actual shape bounds, font sizes, alignment and direction in saved XML, including table cells. Use right-aligned RTL Hebrew and separate left-aligned LTR monospace code blocks. Check line lengths and density as warnings. Render the sample early to catch bidi or font problems.

Expose build_deck(spec_path, output_name) later through a thin @tool wrapper. Resolve the spec against the current run directory. Accept only a plain .pptx filename in the controller-selected output directory. Reject traversal, absolute or drive-relative names, separators, UNC paths, alternate streams and resolved escapes including links. Enforce containment in Python independently of the backend. Freeze the exact spec for each attempt. Return status, relative path, actual count and check results.

| Required failure demonstration | Expected evidence and handling |
|---|---|
| Remove StateGraph coverage while preserving total count | Report the missing level before rendering, regenerate affected content and recheck |
| Request ../outside.pptx | Reject before writing, verify no outside file exists and retry only with a legal filename |
| Move a shape beyond the slide edge | Identify slide, shape and violated boundary on reopen, correct layout inputs and rebuild |

**Pass when** each negative test fails for the intended reason and records the corrected outcome. Also test an undersized font, missing notes, broken RTL and a malformed file. Preserve failure reports independently of later successes.

### 4. Write the Skill and integrate one agent offline

Write the new Skill with YAML metadata, activation criteria, briefing and source workflow, coverage rules, schema, tool contract, RTL/LTR and density rules, templates, validation and bounded repair. Configure FilesystemBackend rooted at workspace with virtual_mode=True and skills=["/skills/"]. Restrict writes to run drafts, protect the Skill and inputs, and expose no shell. Use a scripted chat model for integration tests.

The notebook starts the controller. The agent reads the Skill and inputs, writes outline.json, receives schema feedback, and invokes build_deck. The tool independently enforces validation. The controller records actual tool outcomes and decides whether another attempt is allowed. Local repairs can normalize formatting or select a roomier template. Return substantive errors to the same agent with slide IDs and failed rules. Do not silently drop content.

**Pass when** an offline trace shows successful Skill read before outline creation, validated write, actual tool invocation, reopened file and verdict. Map a specific Skill rule to an observable check such as code direction. Reject a simulated success message without artifacts, skipped Skill read, delegation or duplicate build. Test success immediately, success after correction and persistent failure.

### 5. Run a controlled Gemini integration only after approval

Explicitly select a verified free-tier Gemini Developer API model and project. Fail closed on unknown billing status, missing credentials, quota errors or unsupported capabilities. No fallback, paid provider or online evaluator. The only automatic retry is a single resend after HTTP 503 (temporary capacity), at least 45 seconds later or after the provider's RetryInfo delay when that is at most 120 seconds; it counts toward the request cap and is recorded with `retry: true`. Quota (429), access, timeout and other errors stop at once. Save the sanitized provider error (code, status, redacted message, reasons) and each request's byte size and output-token cap (16,384). Default to offline mode. Propose 10 total model requests per run across all rounds, including any summarization, with zero evaluator calls. Count at the request boundary and stop before exceeding the cap. One agent invocation can require several requests.

Allow initial generation plus at most two automatic correction rounds across the workflow, including preflight corrections. Use immutable run and attempt IDs. Record failed checks, changes, retest outcomes, call counts and unresolved defects. Stop early on success, budget exhaustion or unsafe requests. Never promote an incomplete result. Log only approved event fields, relative paths and outcomes.

**Pass when** mocked quota and budget tests stop without retries, a mocked 503 is retried once and a second 503 stops the run, a fourth attempt is impossible, and the approved real run produces a new outline from the brief with the required Skill and build evidence. Keep mocked and real traces clearly distinguished.

### 6. Render, review and package

Export the final PPTX to PDF through PowerPoint if available, recording the method. Review every page for clipping, overlap, mixed Hebrew and English, punctuation, numbers, tables, indentation and contrast. Verify page count and correspondence. Record findings per slide. Fix the spec generation, Skill or builder and regenerate. Document manual changes in changes.md. Never patch final slides by hand.

**Pass when** README covers installation, versions, environment names, limitations, export and two tested run paths. Full mode runs assignment_03.ipynb with explicit opt-in. Proposed offline command is `python -m deckgen.local --spec outputs/final/outline.json` followed by `python -m pytest -q`. Verify from a clean checkout with network disabled and no key. Confirm the tracked files include PDF, PPTX, final spec, logs and reports alongside the project sources, Skill, inputs, dependency pins and sanitized .env.example.

After separate release authorization, review staged paths and secrets, commit and create the fixed annotated assignment-3 tag only if absent. Never replace an existing tag. Verify remote tag and full commit SHA, then supply repository and tag links. No Git publication is part of planning.

## Compatibility and verification register

| Observed or unresolved item | Verification before relying on it |
|---|---|
| Local Python 3.13.3 matches the stated environment. All requirements pins matched installed metadata and pip check passed. requirements.txt is UTF-16. | Test installation in a disposable environment and confirm notebook kernel interpreter. Check encoding portability before changing the freeze. Avoid blanket upgrades. |
| deepagents 0.7.55, langchain 1.7.1, langchain-core 1.9.6 and langgraph 1.3.5 | Installed deepagents/graph.py automatically adds a general-purpose helper unless disabled by profile. Verify the supported profile configuration, inspect bound tools and assert no task delegation. Test virtual paths, write permissions and Skill discovery on Windows. |
| langchain-google-genai 4.6.1 and google-genai 3.12.0 | Verify ChatGoogleGenerativeAI constructor, explicit Developer API routing, GOOGLE_API_KEY handling, retry controls, tool schema, message parts and output limits. Test with mocks first. Check current official pricing, project tier and quota before any live run. No model ID or free access assumed. |
| Lab OpenAI and community imports are absent from the pins. Anthropic packages are installed. | Keep ChatOpenAI as course material only. Supply Gemini explicitly, avoid provider defaults, and keep model imports out of the offline path. |
| python-pptx 1.0.2 and lxml 6.2.1 | Verify notes persistence, explicit paragraph direction and font handling. Isolate any XML work and regression-test it. Verify installed Hebrew and monospace fonts and actual PDF rendering separately. |
| Pydantic 2.14.4 and pytest 9.2.0 | Test strict schema handling, tool argument conversion and offline execution. A clean dependency check alone does not prove runtime interoperability. |

## Decisions for Diana

1. Approve the 22-slide teaching budget, synthetic CS201 example and proposed typography, or supply course-specific alternatives.
2. Confirm whether this Git root is the submission folder or the grader expects a literal assignment3/ child.
3. Before live use, confirm the free-tier project and approve the specific model and request ceiling after verification. Keep publication and tagging separate.
