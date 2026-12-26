# Assignment 3 — Educational Presentation Generator

The University Course Assistant teaches four levels of abstraction through one question. Which courses must a student complete before CS201? All four examples query the same [synthetic catalog](data/courses.json) and return CS101 and MA101.

**Start with the [22-slide Hebrew PDF](outputs/final/presentation.pdf) or the [editable PowerPoint with speaker notes](outputs/final/presentation.pptx).** The submitted teaching edition was built offline from the [corrected outline](outputs/final/outline.json). The [manual revision record](changes.md) describes the revisions to the original Gemini output.

## Install

The tested environment is Windows, Python 3.13.3 and VS Code with the Python and Jupyter extensions. Open the directory containing [assignment_03.ipynb](assignment_03.ipynb) as the project root. For a fresh checkout, run these commands in PowerShell.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```

If activation is unavailable, substitute `.\.venv\Scripts\python.exe` for `python` in the commands below. Installation requires access to the packages or an existing local package cache. Offline execution requires no model credentials after installation.

[requirements.txt](requirements.txt) pins the environment, including Deep Agents 0.7.55, LangChain 1.7.1, LangGraph 1.3.5, langchain-google-genai 4.6.1, Pydantic 2.14.4, python-pptx 1.0.2, ipykernel 7.4.0 and pytest 9.2.0. PowerPoint is needed for the documented PDF export and visual review. Python builds and inspects PPTX files directly.

## Choose a workflow

Select the project `.venv` kernel in VS Code. Cell numbers below count both Markdown and code from the top. Jupyter execution counters depend on the order in which you run cells.

| Goal | Where to run | Result |
|---|---|---|
| Inspect the original real Gemini run | **Cell 56**, under “Inspect the archived Gemini run offline” | Checks 21 hashes and displays historical tool events and outcomes. No writes or requests. |
| Reproduce the submitted edition | **Cell 54**, under “Rebuild the corrected presentation offline” | Builds a fresh PPTX and saves an independent validation report. |
| Demonstrate the whole project offline | Restart the kernel and select **Run All** with all three live switches set to `False` | Executes local examples, intentional failures and scripted agent workflows, then rebuilds and checks the archive. |
| Generate a new outline with Gemini | Optional live procedure below, cells 51–52 | Uses a single Deep Agent and consumes provider quota. Results vary. |

Cells 54 and 56 each work independently from the project root. Use cell 56 alone to examine evidence without building a deck. Running notebook cells replaces their displayed outputs in the editor. The archived records remain separate.

### Rebuild from the corrected specification without an LLM

From the project root, use a fresh destination with the activated environment.

```powershell
python -m scripts.reviewed_deck outputs/development/reviewed-rebuild
```

The [command](scripts/reviewed_deck.py) loads the corrected outline, checks the schema, catalog, approved sources and Skill rules, then calls [build_deck](deckgen/builder.py) in reviewed mode. It saves one `presentation.pptx`, reopens it, checks the links and prints the results. Existing files are protected against overwrite. Choose a different destination to repeat the command.

Cell 54 uses the same builder and independent [validator](deckgen/validate.py). It assigns a fresh run ID and prints the paths to `outputs/development/reviewed/<id>/presentation.pptx` and `reports/development/reviewed/<id>/validation.json`. The CLI prints its checks to the terminal. Compare the [reviewed validation report](reports/final/validation.json) and [correction report](changes.md#slide-corrections). ZIP timestamps can change the file hash across builds even when slide contents match.

### Optional full Deep Agent generation with Gemini

1. Verify that the specific Google project and model are eligible for free usage, billing is disabled and sufficient quota is available. The switches record operator confirmation. They cannot query account billing. Skip live execution if uncertain.
2. For live use only, copy [.env.example](.env.example) to a local `.env` if one does not exist. Set `GOOGLE_API_KEY` to the project's private key and `GEMINI_MODEL` to `gemini-3.5-flash-lite`, the model used in the archived run. Never put credentials in the notebook, logs or Git. The model selection is cached on import, so restart the kernel after configuration changes.
3. Leave `RUN_LIVE_GEMINI_TEST` and `RUN_LIVE_GEMINI_DECK` set to `False`. These control the optional two-slide pilot and earlier single-outline workflow. Neither is a prerequisite. Cell 42 can check the configured model and key availability without sending a request.
4. Under “Three-section presentation generation”, set only `RUN_LIVE_SECTIONS = True` in cell 51 and run that cell once. Run cell 52 to inspect the trace and validation receipts. Restore the switch to `False` in the source before saving or running the notebook again. Each execution starts a separate run.

The [controller](deckgen/presentation.py) stages the [brief](data/brief.json), [sources](data/sources.json), catalog, reviewed examples, [outline schema](schemas/outline.schema.json) and [presentation Skill](workspace/skills/four-levels-he-deck/SKILL.md) in a restricted workspace. The agent reads the Skill, plans and submits slides 1–6, 7–15 and 16–22. The [section controller](deckgen/sections.py) checks each section and the combined outline. It retains versions and targets failed fields for repair. The agent invokes the builder through a controlled tool. The controller checks actual receipts and the saved file. Delegation and shell execution are disabled.

The [Gemini request meter](deckgen/gemini.py) counts actual provider sends, including tool continuations and retries. Each full run permits at most fourteen sends and two correction rounds in total. Requests are spaced by at least 15 seconds. One HTTP 503 retry may be allowed within the budget after a minimum 45-second wait. There is no paid fallback. Capacity, quota, timeouts and extra tool turns can prevent completion. Check the controller status and artifact checks separately.

## Four abstraction levels

Each workflow loads one Skill into its own workspace. The presentation generator uses [four-levels-he-deck](workspace/skills/four-levels-he-deck/SKILL.md) to produce and check slides. The Level 4 example uses [course-lookup](workspace/skills/course-lookup/SKILL.md) to choose the prerequisite tool and save an answer. The example runs independently of deck generation.

| Slides | Implementation | Responsibility illustrated |
|---|---|---|
| 4–6 | [Building blocks](data/examples/blocks.py) | Declares a tool with `@tool`. The application explicitly executes the proposed call and passes its result back to the model. |
| 7–9 | [LangGraph](data/examples/graph.py) | Builds a `StateGraph`. A typed state records the course ID, result and status. A conditional edge routes lookup to found or unknown. |
| 10–12 | [LangChain agent](data/examples/agent.py) | `create_agent` manages the model/tool loop. Middleware records the tool name and status. |
| 13–15 | [Deep Agent](data/examples/deep.py) | `create_deep_agent` combines planning, a [lookup Skill](workspace/skills/course-lookup/SKILL.md) and a temporary filesystem. The answer is read back from the saved file. Delegation to subagents is optional and disabled here. |

In [deckgen/course.py](deckgen/course.py), `@tool` wraps the typed Python lookup function and exposes its name, description and input schema. `bind_tools` makes the tool available. A `HumanMessage` carries the question. The returned `AIMessage.tool_calls` describes a proposed action. Only `prerequisites.invoke(call)` performs the lookup and returns a `ToolMessage` with the matching call ID. Cells 18–19 demonstrate this distinction. The local `CourseModel` scripts model decisions using the interface taught with `ChatOpenAI`. The framework calls and the catalog lookup execute locally. No OpenAI credentials are needed.

## Execution evidence

Run `f0d62c4f1241469c90b77f44dcc9af79` finished as **`passed` with 10 successful HTTP requests, zero retries and one repair**. The [first combined check](reports/gemini-run/sections/combined-0.json) flagged fields on slides 4, 18, 20 and 22. Sections A and C were repaired, B was retained and the [second combined check](reports/gemini-run/sections/combined-1.json) passed.

The [agent's outline](outputs/gemini-run/0/outline.json) produced a [22-slide deck](outputs/gemini-run/0/presentation.pptx) that [passed independent validation](reports/gemini-run/0/checks.json) with one warning. The [trace](reports/gemini-run/trace.jsonl) preserves the Skill read, submissions, repair, build and verdict, and the [summary](reports/gemini-run/summary.json) records the outcome.

Visual review then found clipped code and other layout defects that the validator had missed. The [revision record](changes.md) lists the fixes and every edited slide. The submitted deck is therefore a corrected edition of the agent's output. Rebuilding it does not replay a Gemini conversation.

The [SHA-256 inventory](reports/gemini-run.sha256) covers ten outputs and eleven reports. Paths embedded in the records describe the historical run. Cell 56 reads the archived copies.

An earlier run, `d385104ab85a4fc19314663fedf7d08a`, stopped at its former ten-request limit. Its [outputs](outputs/original/0/outline.json), [reports](reports/original/summary.json) and [inventory](reports/original.sha256) are also kept.

## Course materials

The original Lab 4 notebook, `slide_kit.py` and one-slide Skill come from the course repository under the MIT License. [Third-party notices](THIRD_PARTY_NOTICES.md) list the unmodified copies and the adapted layout code.

## Tests and visual review

```powershell
python -m pytest tests/ -q
python -m pytest -q tests/test_reviewed_deck.py
```

The suite uses offline provider doubles and temporary files. The focused test rebuilds into a temporary directory without API keys, blocks network connections and compares slide and notes XML. The notebook also demonstrates three intentional failures and their handling. Archived reports cover a [missing level](reports/62635ce3adb547408aa9d40544b7fe20/summary.json), [unsafe output path](reports/7ec09c8a3ea44c84a4f8235d2888ef9c/summary.json) and [out-of-bounds shape](reports/5456efc240dd4ea1a47740f5760e340f/summary.json).

For a matching PDF, open the generated PPTX in Microsoft PowerPoint on Windows with Arial and Consolas available. Export all slides as PDF using standard quality without editing the slides. Review the right-to-left Hebrew, left-to-right Python, diagrams, tables, punctuation and wrapping at presentation size. Correct issues in the specification or builder and rebuild. The submitted PDF was exported with PowerPoint. The reviewed builder produces equivalent slide content and link targets.

The corrected version has one advisory warning on slide 22. The eleven source IDs occupy about 607 of 612 available points in the reviewed PowerPoint rendering. They fit on one line. Font substitution can change wrapping. The eleven hyperlinks match the source registry. Opening external references requires internet access.
