# Manual changes to the presentation

The submitted deck comes from Gemini run `f0d62c4f1241469c90b77f44dcc9af79`, which finished as `passed` after 10 requests and one automatic repair. The [agent's outline](outputs/gemini-run/0/outline.json) was corrected in a copy, the [final outline](outputs/final/outline.json), and the deck was rebuilt from it. No PowerPoint slides were edited manually.

Slides 2, 4, 9, 15, 16, 17 and 21 are unchanged from the agent's outline. In total 36 of 202 slide fields changed.

## Slide corrections

| Slide | Changes made after review |
|---|---|
| 1 | "Deep frameworks" became "deep agents" in the subtitle and notes. |
| 3 | Fixed the title grammar. Clarified that the developer, not the system, chooses one of the four implementations. |
| 5 | Fixed a typo in the title, the wording of the manual tool call and the word for decorator in the notes. Removed a third introduction line that repeated the output, to give the code room. |
| 6 | Removed an exaggerated claim of a "complete" fit. |
| 7 | Fixed a spelling mistake, the term for typed state and the description of the two result nodes. |
| 8 | Fixed a garbled phrase and named the result nodes correctly in the text and notes. |
| 10 | Corrected the Hebrew term for middleware. The notes now describe the real loop and what `audit` records. |
| 11 | Corrected wording and spelling. |
| 12 | Replaced "infinite loops" with repeated steps, in the limitation and notes. |
| 13 | Shortened the API list from four names to two because it ran into its label. Removed "external" from the description of Skills. |
| 14 | Described the workspace as temporary, not isolated. Fixed a broken word in the notes. Removed a repetitive third introduction line. |
| 18 | Rewritten. The agent's text did not explain the difference between a tool and a Skill. |
| 19-20 | Rewritten to report this run: three sections, one repair, ten requests and the clipped code found in visual review. |
| 22 | Replaced. The agent listed four sources with mixed-direction titles. The slide now links all eleven. |

## Layout and rule fixes

The agent's [PowerPoint](outputs/gemini-run/0/presentation.pptx) passed the validator, but visual review found code cut off on slides 5 and 14, an API list overflowing on slide 13 and reversed English titles on slide 22. These were fixed in the project, with tests, before rebuilding.

- The [layout](deckgen/layouts.py) leaves room for 14 code lines below a three-line introduction and keeps English phrases in order.
- The [validator](deckgen/validate.py) reports clipped code and overlong API lists as repairable errors.
- The [presentation Skill](workspace/skills/four-levels-he-deck/SKILL.md) states both limits.

Run against the new rules, the agent's outline has one remaining error, the API list on slide 13.

## Earlier runs

- Run `d385104ab85a4fc19314663fedf7d08a` produced the first submitted edition and stopped at its ten-request limit. Its [outline](outputs/original/0/outline.json) and [reports](reports/original/summary.json) are kept. Nearly every slide was edited by hand afterwards, so the Skill, validator and code examples were revised to require the missing content from the agent. The limit rose from ten to fourteen.
- Run `75253521fa264567ac72c06f2a20810c` was rejected after eight requests. Each section ended with an extra closing bracket, and the agent then resubmitted a section. Surplus closing brackets are now trimmed and logged.
- Run `9ae5ae209daf4ac2b91059161b494528` was rejected after five requests because a section arrived out of order. The controller now redirects the agent instead of ending the run.

The two rejected runs produced no deck, and their files are not included.

## Submission tag

The `assignment-3` tag first pointed to commit `acc86609face34ad45c8961d2cf0b042a0f01592`. With the lecturer's approval it was moved to the commit containing this revision. The earlier commit remains in the history of `main`.
