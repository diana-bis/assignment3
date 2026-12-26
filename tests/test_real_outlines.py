"""Offline regressions for preserved Gemini run 72a290fb95294119a156720be4f751f5."""
import json
from pathlib import Path

import pytest
from pptx import Presentation

from deckgen.builder import build_deck
from deckgen.presentation import check_skill
from deckgen.validate import check_outline, inspect_deck
from support import current_rules


FIXTURES = Path(__file__).parent / "fixtures/gemini/72a290fb95294119a156720be4f751f5"


def draft(attempt):
    return json.loads((FIXTURES / f"attempt-{attempt}.json").read_bytes())


def errors(data):
    return check_outline(json.dumps(data))[1].errors


@pytest.mark.parametrize("attempt", [0, 1, 2])
def test_collect_all_fields(attempt):
    data = draft(attempt)
    issues = errors(data)
    deps = [e for e in issues if e["field"] == "dependencies"]
    assert [e["slide"] for e in deps] == ["s08", "s11", "s14"]
    assert deps[0]["invalid_value"] == ["graph"]
    assert all(e["expected"] and e["correction"] and e["detail"] for e in issues)
    refs = [e for e in issues if e["slide"] == "s22"]
    assert len(refs) == (4 if attempt < 2 else 0)
    for i, error in enumerate(refs):
        assert error["field"] == f"content[{i}]"
        assert error["invalid_value"] == data["slides"][-1]["content"][i]
        assert "Hebrew" in error["correction"]
    # A mixed-language explanation fixes only the bibliography.
    data["slides"][-1]["content"] = ["מקור מידע: " + t for t in data["slides"][-1]["content"]]
    assert errors(data) == deps


def independent_examples():
    data = current_rules(draft(2))
    for slide in data["slides"]:
        if slide["type"] == "code":
            slide["dependencies"] = []
    return data


@pytest.mark.parametrize("dep,valid", [
    ("graph", False), ("langchain", False), ("s04", False), ("s05", True),
    ("s08", False), ("s11", False)])
def test_code_order_and_source_ids(dep, valid):
    data = independent_examples()
    graph = data["slides"][7]
    assert graph["id"] == "s08" and "graph" in graph["source_ids"]
    graph["dependencies"] = [dep]
    assert (not errors(data)) == valid


def test_diagnostic_build(tmp_path):
    raw = json.dumps(independent_examples(), ensure_ascii=False).encode()
    outline, preflight = check_outline(raw)
    assert outline and not preflight.errors
    check_skill(outline, preflight)
    assert not preflight.errors
    path = tmp_path / "offline-diagnostic.pptx"
    build_deck(raw, path)
    report = inspect_deck(raw, path).report()
    assert report["passed"] and report["slide_count"] == 22
    deck = Presentation(path)
    for spec, slide in zip(outline.slides, deck.slides, strict=True):
        assert slide.notes_slide.notes_text_frame.text == spec.notes
        if spec.type == "code":
            assert next(s.text for s in slide.shapes if s.name == "code") == spec.code
