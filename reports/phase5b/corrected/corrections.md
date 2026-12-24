# Offline educational revision

Source run d385104ab85a4fc19314663fedf7d08a. This is a separately edited and rebuilt teaching edition. The original controller status remains request_limit. All 21 original files matched the earlier SHA-256 inventory.

| Slides | Corrections |
|---|---|
| 1-3 | Shortened objectives. The RTL diagram shows a single choice among four implementations and gives the actual CS201 result. |
| 4-6 | Distinguished a scripted tool proposal from Python execution. The Skill requires ChatOpenAI as a named API. Slide 4 explicitly identifies it as unused. |
| 7-9 | Matched CourseState, the conditional edge after lookup and found/unknown routes. Explained the difference between a missing course and an empty prerequisite list. |
| 10-12 | Assigned loop management to the runtime. Explained the scope of audit and how to retain its event list. |
| 13-15 | Explained Skill discovery, task planning, restricted temporary files and comparison of the saved answer against the final message. |
| 16-18 | Compared bind_tools, StateGraph, create_agent and create_deep_agent on one task. Separated tools from Skill instructions. |
| 19-21 | Explained section generation, one correction, independent checks and the request limit. Returned to the two catalog prerequisites. |
| 22 | Linked eleven Hebrew labels to the source registry, including all labs, tools and Deep Agents. Verified target strings in both formats offline. Live URL availability was not tested. |

## Verification

Checked deckgen/course.py, deckgen/agent.py, the local catalog, the saved run and all four data/examples modules. Code, dependencies and output provenance remain unchanged. The examples require the project environment. All 21 tests in test_course_levels.py, test_builder.py and test_validation.py passed.

All 22 notes were rewritten in Hebrew. Reviewed all PowerPoint renders, including a pixel comparison and fresh inspection of every changed page after final refinements. No visible clipping or reversed English phrases remained. No Arabic script or replacement characters were found in the slide and notes XML. Code is 17 pt. The three original warnings cleared. The single new warning concerns the full list of IDs on slide 22. PowerPoint measured 607 pt of text in a 612 pt box on one line.

Run python -m scripts.reviewed_deck NEW_DIRECTORY from the repository root to rebuild from the corrected outline. Export the result using PowerPoint PDF export. The original notebook and Gemini workflow remain unchanged.
