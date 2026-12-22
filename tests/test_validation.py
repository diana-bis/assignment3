import json

from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.util import Pt
import pytest

from deckgen.builder import build_deck
from deckgen.catalog import ROOT
from deckgen.validate import inspect_deck, check_outline

RAW = (ROOT / "tests/fixtures/outline.json").read_bytes()


@pytest.fixture(scope="module")
def original(tmp_path_factory):
    path = tmp_path_factory.mktemp("check") / "original.pptx"
    build_deck(RAW, path)
    return path


def shape(slide, name):
    return next(s for s in slide.shapes if s.name == name)


def test_bundle(original):
    report = inspect_deck(RAW, original).report()
    assert report["passed"] and report["slide_count"] == 22
    assert not report["errors"]


def test_real_mutations(original, tmp_path):
    deck = Presentation(original)
    slides = deck.slides
    slides[0].notes_slide.notes_text_frame.clear()
    title = shape(slides[1], "title")
    title.top = -Pt(5)
    title.text_frame.paragraphs[0].runs[0].font.size = Pt(9)
    shape(slides[2], "node-0").text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
    code = shape(slides[4], "code").text_frame.paragraphs[0]
    code._p.pPr.set("rtl", "1")
    code.runs[0].font.name = "Arial"
    shape(slides[6], "content").text = "Changed"
    cell = shape(slides[15], "comparison").table.cell(1, 1)
    cell.text_frame.paragraphs[0].runs[0].font.size = Pt(8)
    cell.text_frame.paragraphs[0]._p.pPr.set("rtl", "1")
    path = tmp_path / "mutated.pptx"
    deck.save(path)
    result = inspect_deck(RAW, path)
    assert not result.report()["passed"]
    errors = {(e["rule"], e["slide"], e["shape"]) for e in result.errors}
    assert {("notes", "s1", None), ("font_size", "s2", "title"),
            ("bounds", "s2", "title"), ("direction", "s3", "node-0"),
            ("monospace", "s5", "code"), ("direction", "s5", "code"),
            ("content", "s7", "content"), ("font_size", "s16", "comparison[1,1]"),
            ("direction", "s16", "comparison[1,1]")} <= errors


def test_missing_corrupt_and_invalid(tmp_path):
    path = tmp_path / "broken.pptx"
    assert inspect_deck(RAW, path).errors[0]["rule"] == "package"
    path.write_bytes(b"bad zip")
    assert inspect_deck(RAW, path).errors[0]["rule"] == "package"
    assert inspect_deck(b"{}", path).errors[0]["rule"] == "outline"


def test_density_warning():
    data = json.loads(RAW)
    data["slides"][1]["content"] *= 8
    data["slides"][1]["notes"] = "קצר"
    _, checks = check_outline(json.dumps(data))
    assert not checks.errors
    assert {w["rule"] for w in checks.warnings} == {"density", "notes_length"}
