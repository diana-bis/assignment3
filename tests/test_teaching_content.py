"""The slides must show the required APIs, delegation and division of responsibility."""
import ast
import json

import pytest
from pptx import Presentation

from deckgen.builder import build_deck
from deckgen.catalog import DATA, ROOT
from deckgen.presentation import PresentationRun
from deckgen.sections import Sections
from deckgen.section_validation import SECTIONS
from deckgen.validate import check_outline, check_skill, inspect_deck
from support import current_rules

FIXTURE = ROOT / "tests/fixtures/outline.json"
RECORDED = ROOT / "tests/fixtures/gemini/72a290fb95294119a156720be4f751f5/attempt-2.json"


def names(level):
    """Names actually used by the example's code, ignoring comments and imports."""
    tree = ast.parse((DATA / "examples" / f"{level}.py").read_text(encoding="utf-8"))
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}


@pytest.mark.parametrize("level,required", [
    ("blocks", {"tool", "bind_tools", "invoke", "tool_calls"}),
    ("graph", {"StateGraph", "add_node", "add_edge", "add_conditional_edges", "compile"}),
    ("agent", {"create_agent"}),
    ("deep", {"create_deep_agent", "FilesystemBackend"}),
])
def test_example_uses_the_taught_api(level, required):
    assert required <= names(level)


@pytest.mark.parametrize("level", ["blocks", "graph", "agent", "deep"])
def test_example_fits_code_panel(level):
    lines = (DATA / "examples" / f"{level}.py").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) <= 14 and max(map(len, lines)) <= 65


def complete():
    return current_rules(json.loads(FIXTURE.read_bytes()))


def skill_errors(data):
    outline, checks = check_outline(json.dumps(data))
    assert outline is not None, checks.errors
    check_skill(outline, checks)
    return {(e["rule"], e["slide"]) for e in checks.errors}


def test_complete_teaching_content_is_accepted():
    assert skill_errors(complete()) == set()


@pytest.mark.parametrize("index,field,value,rule", [
    (3, "api", ["ChatOpenAI"], "skill_api"),
    (3, "api", ["@tool", "ChatOpenAI"], "skill_api"),
    (3, "content", ["המודל מחזיר הודעה"], "skill_messages"),
    (12, "content", ["תכנון וקבצים"], "skill_delegation"),
    (5, "saves", None, "skill_saves"),
    (14, "developer", None, "skill_developer"),
    (14, "developer", "אחריות " * 12, "skill_developer"),
])
def test_missing_teaching_content_is_reported(index, field, value, rule):
    data = complete()
    data["slides"][index][field] = value
    assert skill_errors(data) == {(rule, data["slides"][index]["id"])}


def test_agent_can_repair_missing_teaching_content(tmp_path):
    good = current_rules(json.loads(RECORDED.read_bytes()))
    for slide in good["slides"]:
        if slide["type"] == "code":
            slide["dependencies"] = []
    bad = json.loads(json.dumps(good))
    edits = []
    for i, field in ((3, "content"), (12, "content"), (5, "saves"), (14, "developer")):
        edits.append(dict(slide_id=good["slides"][i]["id"], field=field,
                          value=good["slides"][i][field]))
        if field == "content":
            bad["slides"][i][field] = ["תוכן חסר"]
        else:
            del bad["slides"][i][field]
    (tmp_path / "o").mkdir()
    (tmp_path / "r").mkdir()
    store = Sections(tmp_path / "o", tmp_path / "r", [])
    for name, indexes in SECTIONS.items():
        store.submit(name, json.dumps([bad["slides"][i-1] for i in indexes]))
        assert store.validate(check_skill) is None
    assert store.repair(json.dumps(dict(patches=edits)))
    assert json.loads(store.validate(check_skill)) == good


def test_comparison_shows_savings_and_responsibility(tmp_path):
    raw = json.dumps(complete())
    path = tmp_path / "deck.pptx"
    build_deck(raw, path)
    assert inspect_deck(raw, path).report()["passed"]
    deck = Presentation(path)
    table = next(s for s in deck.slides[15].shapes if s.name == "comparison").table
    rows = [[c.text for c in r.cells] for r in table.rows]
    assert rows[0] == ["באחריות המפתח", "מה נחסך", "API", "רמה"]
    applications = [s for s in complete()["slides"] if s["type"] == "application"]
    assert [r[:2] for r in rows[1:]] == [[s["developer"], s["saves"]] for s in applications]
    table.cell(2, 0).text_frame.paragraphs[0].runs[0].text = "אחר"
    deck.save(tmp_path / "changed.pptx")
    assert ("content", "comparison") in {(e["rule"], e["shape"]) for e in inspect_deck(
        raw, tmp_path / "changed.pptx").errors}


def test_bibliography_punctuation_is_hebrew(tmp_path):
    raw = (ROOT / "outputs/final/outline.json").read_bytes()
    path = tmp_path / "deck.pptx"
    build_deck(raw, path, reviewed=True)
    content = next(s for s in Presentation(path).slides[-1].shapes if s.name == "content")
    for paragraph in content.text_frame.paragraphs:
        assert {r._r.rPr.get("lang") for r in paragraph.runs} == {"he-IL"}


def test_reviewed_code_size_fits_panel(tmp_path):
    raw = (ROOT / "outputs/final/outline.json").read_bytes()
    path = tmp_path / "deck.pptx"
    build_deck(raw, path, reviewed=True)
    for slide in Presentation(path).slides:
        for shape in slide.shapes:
            if shape.name == "code":
                lines = shape.text_frame.paragraphs
                size = max(r.font.size.pt for p in lines for r in p.runs)
                # Consolas needs 1.17 em per line. Leave visible space above and below.
                needed = sum(size * 1.17 * p.line_spacing for p in lines)
                assert needed <= shape.height.pt - 10


def test_decorator_stays_left_to_right_in_hebrew(tmp_path):
    raw = (ROOT / "outputs/final/outline.json").read_bytes()
    path = tmp_path / "deck.pptx"
    build_deck(raw, path, reviewed=True)
    content = next(s for s in Presentation(path).slides[4].shapes if s.name == "content")
    run = next(r for p in content.text_frame.paragraphs for r in p.runs if "tool" in r.text)
    assert run.text == "@tool" and run._r.rPr.get("lang") == "en-US"


def test_request_limit_is_fourteen(tmp_path):
    from deckgen.gemini import Meter
    assert Meter(14).limit == 14
    assert PresentationRun(root=tmp_path).model.budget == 14
    for create in (lambda: Meter(15), lambda: PresentationRun(root=tmp_path, budget=15)):
        with pytest.raises(ValueError):
            create()


def test_scripted_sections_meet_teaching_rules(tmp_path):
    job = PresentationRun(root=tmp_path, sectioned=True)
    result = job.execute()
    assert result["status"] == "passed", result["remaining"]
    raw = (tmp_path / result["path"]).with_name("outline.json").read_bytes()
    assert skill_errors(json.loads(raw)) == set()


def test_three_line_introduction_leaves_room_for_code(tmp_path):
    """Run f0d62c4f clipped 14 code lines below a three-line introduction."""
    data = complete()
    data["slides"][4]["content"] = ["שורה ראשונה", "שורה שנייה", "שורה שלישית"]
    path = tmp_path / "deck.pptx"
    build_deck(json.dumps(data), path)
    assert inspect_deck(json.dumps(data), path).report()["passed"]
    shape = next(s for s in Presentation(path).slides[4].shapes if s.name == "code")
    needed = sum(16 * 1.17 * p.line_spacing for p in shape.text_frame.paragraphs)
    assert needed <= shape.height.pt


def test_clipped_code_is_an_error(tmp_path):
    data = complete()
    data["slides"][4]["content"] = ["שורה"] * 4
    path = tmp_path / "deck.pptx"
    build_deck(json.dumps(data), path)
    errors = inspect_deck(json.dumps(data), path).errors
    assert [(e["rule"], e["slide"], e["shape"]) for e in errors] == [("overflow", "s5", "code")]


def test_api_names_must_fit_their_row():
    data = complete()
    data["slides"][12]["api"] = ["create_deep_agent", "FilesystemBackend",
                                 "TodoListMiddleware", "course_workspace"]
    assert skill_errors(data) == {("skill_api", "s13")}


@pytest.mark.parametrize("phrase", ["Building blocks", "python-pptx documentation",
                                    "State and routing in LangGraph", "Lab 1"])
def test_english_phrase_keeps_its_word_order(tmp_path, phrase):
    data = complete()
    data["slides"][1]["content"] = [f"מקור: {phrase}, להמשך"]
    path = tmp_path / "deck.pptx"
    build_deck(json.dumps(data), path)
    content = next(s for s in Presentation(path).slides[1].shapes if s.name == "content")
    assert phrase in [r.text for r in content.text_frame.paragraphs[0].runs]
