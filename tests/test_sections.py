"""Regressions for genuine recorded outlines and section-specific edits."""
import json
from copy import deepcopy

import pytest

from deckgen.catalog import ROOT
from deckgen.presentation import PresentationRun, check_skill
from deckgen.sections import Sections, SectionError
from deckgen.section_validation import SECTIONS

FIXTURES = ROOT / "tests/fixtures/gemini/72a290fb95294119a156720be4f751f5"


def recorded(attempt):
    return json.loads((FIXTURES / f"attempt-{attempt}.json").read_bytes())


def replay(tmp_path, data):
    (tmp_path / "out").mkdir()
    (tmp_path / "reports").mkdir()
    store = Sections(tmp_path / "out", tmp_path / "reports", [])
    for name, indexes in SECTIONS.items():
        part = [data["slides"][i-1] for i in indexes]
        store.submit(name, json.dumps(part))
        store.validate(check_skill)
    assert json.loads((store.outputs / "combined-0.json").read_bytes()) == data
    return store


@pytest.mark.parametrize("attempt", [0, 1, 2])
def test_real_outlines_roundtrip_and_section_local_errors(tmp_path, attempt):
    store = replay(tmp_path, recorded(attempt))
    assert list(store.parts) == ["A", "B", "C"]
    assert [len(p) for p in store.parts.values()] == [6, 9, 7]
    errors = [json.loads((store.reports / k / "0.json").read_bytes())["errors"]
              for k in SECTIONS]
    assert errors[0] == []
    assert [e["slide"] for e in errors[1]] == ["s08", "s11", "s14"]
    assert len(errors[2]) == (4 if attempt < 2 else 0)
    assert all(e["field"] == "content" for e in errors[2])


def test_cross_section_dependencies_and_sources_survive(tmp_path):
    data = recorded(2)
    for i, deps in [(7, ["s05", "graph"]), (10, ["s05", "s08"]), (13, ["s11"])]:
        data["slides"][i]["dependencies"] = deps
    store = replay(tmp_path, data)
    before = deepcopy(store.versions)
    assert {e["slide"] for e in store.errors} == {"s08"}

    def correct(value):
        return store.repair(json.dumps({"patches": [
            dict(slide_id="s08", field="dependencies", value=value)]}))

    assert not correct([])  # Would discard a genuine dependency.
    assert correct(["s05"])
    raw = store.validate(check_skill)
    data["slides"][7]["dependencies"] = ["s05"]
    assert json.loads(raw) == data
    assert all(store.versions[k] == before[k] for k in "AC")
    store.verify(raw)
    with pytest.raises(SectionError):
        store.verify(b"{}")


@pytest.mark.parametrize("field,value", [("id", "s05"), ("type", "explanation"),
                                         ("level", "deep"), ("source_ids", ["unknown"]),
                                         ("input", "MA101"), ("expected_output", ["CS999"]),
                                         ("dependencies", ["s11"])])
def test_shared_slot_contract(tmp_path, field, value):
    data = recorded(2)
    data["slides"][7][field] = value
    store = replay(tmp_path, data)
    assert any(e.get("section") == "B" and e.get("slide") == "s08" and e["field"] == field
               for e in store.errors)


def test_unchanged_sections_are_protected(tmp_path):
    store = replay(tmp_path, recorded(2))
    before = deepcopy(store.parts)
    assert not store.repair(json.dumps({"patches": [
        dict(slide_id="s01", field="title", value="אסור")]}))
    assert not store.repair(json.dumps({"replacements": {"A": store.parts["A"]}}))
    with pytest.raises(SectionError):
        store.repair("{}")
    assert store.parts == before


def test_reject_reordered_or_repeated_sections(tmp_path):
    store = Sections(tmp_path, tmp_path, [])
    with pytest.raises(SectionError):
        store.submit("B", "[]")
    store.submit("A", "[]")
    with pytest.raises(SectionError):
        store.submit("A", "[]")


def test_scripted_section_agent(tmp_path):
    job = PresentationRun(root=tmp_path, sectioned=True)
    result = job.execute()
    assert result["status"] == "passed" and result["mode"] == "scripted"
    assert result["requests"] == 7 and job.meter is None
    assert result["attempts"][0]["slide_count"] == 22


def test_real_b_and_c_in_one_patch(tmp_path):
    initial = recorded(0)
    store = replay(tmp_path, initial)
    refs = recorded(2)["slides"][-1]["content"]
    edits = [dict(slide_id="s22", field="content", value=refs)]
    for slide in initial["slides"]:
        if slide.get("dependencies"):
            assert set(slide["dependencies"]) <= set(store.spec["brief"]["allowed_source_ids"])
            edits.append(dict(slide_id=slide["id"], field="dependencies", value=[]))
    assert store.repair(json.dumps(dict(patches=edits)))
    assembled = json.loads(store.validate(check_skill))
    assert store.round == 1 and store.versions["A"]["version"] == 0
    assert assembled["slides"][:6] == initial["slides"][:6]
    assert [s["source_ids"] for s in assembled["slides"]] == [
        s["source_ids"] for s in initial["slides"]]
