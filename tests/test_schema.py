"""Only trusted, imported examples execute. Outline strings are data."""
import inspect
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pydantic import TypeAdapter, ValidationError

from data.examples import agent, blocks, deep, graph
from deckgen.catalog import DATA, ROOT, Catalog
from deckgen.schema import (Brief, Example, Outline, Registry, SlideSpec,
                            load_inputs, validate_outline)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def draft():
    return json.loads((FIXTURES / "outline.json").read_bytes())


def check(draft):
    return validate_outline(json.dumps(draft), *load_inputs())


@pytest.mark.parametrize("name,model", [
    ("courses", Catalog), ("brief", Brief), ("sources", Registry),
    ("outline", Outline), ("slide", SlideSpec),
])
def test_exported_schema(name, model, draft):
    schema = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_bytes())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    if name == "slide":
        for slide in draft["slides"]:
            validator.validate(slide)
    elif name == "outline":
        validator.validate(draft)
    else:
        validator.validate(json.loads((DATA / f"{name}.json").read_bytes()))
    schema.pop("$schema")
    assert schema == TypeAdapter(model).json_schema()


def test_examples(draft):
    outline = check(draft)
    assert not outline.note_warnings()
    modules = {"agent": agent, "graph": graph, "deep": deep, "blocks": blocks}
    for slide in outline.slides:
        if isinstance(slide, Example):
            module = modules[slide.level]
            assert slide.code == inspect.getsource(module).strip()
            assert module.run(slide.input) == slide.expected_output
            assert module.run("CS101") == []
            with pytest.raises(KeyError):
                module.run("CS999")


@pytest.mark.parametrize("size", [19, 20, 22, 24, 25])
def test_boundaries(draft, size):
    slides = draft["slides"]
    if size < 22:
        del slides[16:16 + 22 - size]
    for i in range(22, size):
        slides.append(dict(slides[16], id=f"extra{i}"))
    assert len(slides) == size
    if 20 <= size <= 24:
        assert len(Outline.model_validate(draft).slides) == size
        if size != 22:
            with pytest.raises(ValueError, match="count"):
                check(draft)
    else:
        with pytest.raises(ValidationError):
            Outline.model_validate(draft)


@pytest.mark.parametrize("index,key,value", [
    (0, "id", "s2"), (0, "unexpected", True), (0, "title", "English"),
    (0, "notes", "  "), (0, "source_ids", []), (0, "source_ids", ["unknown"]),
    (0, "content", ["דוגמה TODO"]), (2, "type", "divider"),
    (3, "transition", ""), (3, "api", []), (4, "code", "if :"),
    (4, "dependencies", ["s5"]), (4, "input", "CS101"),
    (4, "output_kind", "assumed"), (4, "expected_output", []),
    (5, "limitation", ""), (5, "use_case", ""), (15, "type", "explanation"),
])
def test_invalid_slide(draft, index, key, value):
    draft["slides"][index][key] = value
    with pytest.raises(ValueError):
        check(draft)


def test_level_requires_substantive_slides(draft):
    for slide in draft["slides"][6:9]:
        slide["level"] = "blocks"
    with pytest.raises(ValueError, match="graph: missing"):
        check(draft)


def test_short_notes_flagged(draft):
    draft["slides"][0]["notes"] = "הערה קצרה"
    assert check(draft).note_warnings() == ["s1"]


@pytest.mark.parametrize("key,value", [
    ("id", "lab2"), ("title", "  "), ("url", "invalid"),
    ("checked_on", "2026-02-30"), ("type", "forum"),
])
def test_invalid_registry(key, value):
    data = json.loads((DATA / "sources.json").read_bytes())
    data["sources"][0][key] = value
    with pytest.raises(ValidationError):
        Registry.model_validate_json(json.dumps(data))


def test_registered_but_disallowed_source(draft):
    brief, registry, catalog = load_inputs()
    brief.allowed_source_ids.remove("lab1")
    with pytest.raises(ValueError, match="unapproved source"):
        validate_outline(json.dumps(draft), brief, registry, catalog)


def test_small_fixture_only_valid_per_slide():
    sample = json.loads((FIXTURES / "sample.json").read_bytes())
    assert len(TypeAdapter(list[SlideSpec]).validate_python(sample["slides"])) == 3
    with pytest.raises(ValidationError, match="at least 20"):
        Outline.model_validate(sample)
