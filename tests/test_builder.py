"""Exercise real PowerPoint files, including a clean interpreter rebuild."""
import json
import os
import subprocess
import sys
from zipfile import BadZipFile

import pytest
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pydantic import ValidationError

from deckgen.builder import build_deck, verify, visible
from deckgen.catalog import ROOT
from deckgen.schema import Outline

FIX = ROOT / "tests" / "fixtures"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    output = tmp_path_factory.mktemp("pptx") / "full.pptx"
    raw = (FIX / "outline.json").read_bytes()
    assert build_deck(raw, output)["slide_count"] == 22
    return output, Outline.model_validate_json(raw).slides


def test_roundtrip(built):
    path, specs = built
    deck = Presentation(path)
    assert deck.slide_width * 9 == deck.slide_height * 16
    for slide, spec in zip(deck.slides, specs, strict=True):
        assert slide._element.cSld.get("name") == spec.id
        assert slide.notes_slide.notes_text_frame.text == spec.notes
        texts = dict(visible(slide))
        assert texts["title"] == spec.title
        assert texts["sources"] == "  ·  ".join(spec.source_ids)
        if spec.type == "diagram":
            assert " ← ".join(v for k, v in texts.items() if k.startswith("node-")) == spec.content[0]
        else:
            assert texts["content"] == "\n".join(spec.content)
        if spec.type == "code":
            assert texts["code"] == spec.code
            assert texts["input"] == spec.input
            assert texts["output"] == ", ".join(spec.expected_output)
        if spec.type == "table":
            assert "create_deep_agent" in texts["comparison"]
        if spec.type == "mechanism":
            assert texts["detail-1"] == spec.transition
        if spec.type == "application":
            assert texts["detail-0"] == spec.limitation
            assert texts["detail-1"] == spec.use_case


def test_geometry_fonts_and_direction(built):
    deck = Presentation(built[0])
    for slide in deck.slides:
        for shape in slide.shapes:
            assert 0 <= shape.left <= deck.slide_width - shape.width
            assert 0 <= shape.top <= deck.slide_height - shape.height
            frames = ([c.text_frame for c in shape.table.iter_cells()] if shape.has_table
                      else [shape.text_frame] if shape.has_text_frame else [])
            for frame in frames:
                for p in frame.paragraphs:
                    if not p.text:
                        continue
                    rtl = any("א" <= char <= "ת" for char in p.text)
                    assert p._p.pPr.get("rtl") == str(int(rtl))
                    assert p.alignment == (PP_ALIGN.RIGHT if rtl else PP_ALIGN.LEFT)
                    for run in p.runs:
                        minimum = {"title": 30, "page": 14, "sources": 14, "section": 14,
                                   "code": 16, "comparison": 16, "input": 16, "output": 16}
                        assert run.font.size.pt >= minimum.get(shape.name, 20)
                        if shape.name == "code":
                            assert run.font.name == "Consolas"


def test_mixed_language(tmp_path):
    draft = json.loads((FIX / "sample.json").read_bytes())
    example = draft["slides"][1]
    example["title"] = "מימוש ב־Python (CS201) לשנת 2026"
    example["code"] = 'def lookup():\n    return "שלום CS201"'
    out = tmp_path / "mixed.pptx"
    build_deck(json.dumps(draft), out, preview=True)
    shapes = {s.name: s for s in Presentation(out).slides[1].shapes}
    runs = shapes["title"].text_frame.paragraphs[0].runs
    assert [r.text for r in runs if r._r.rPr.get("lang") == "en-US"] == ["Python", "CS201"]
    for key, direction in [("code", "0"), ("title", "1")]:
        assert shapes[key].text == example[key]
        assert all(p._p.pPr.get("rtl") == direction for p in shapes[key].text_frame.paragraphs)


@pytest.mark.parametrize("name,preview,count", [("sample", True, 3), ("outline", False, 22)])
def test_fresh_process(tmp_path, name, preview, count):
    output = tmp_path / "fresh.pptx"
    command = [sys.executable, "-m", "deckgen.local", "--spec", str(FIX / f"{name}.json"),
               "--output", str(output)]
    if preview:
        command.append("--preview")
    env = {k: v for k, v in os.environ.items() if k in
           {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "USERPROFILE"}}
    run = subprocess.run(command, cwd=ROOT, env=env, capture_output=True,
                         check=True, text=True, timeout=60)
    assert json.loads(run.stdout)["slide_count"] == count
    assert len(Presentation(output).slides) == count
    again = tmp_path / "again.pptx"
    build_deck((FIX / f"{name}.json").read_bytes(), again, preview=preview)
    for a, b in zip(Presentation(output).slides, Presentation(again).slides, strict=True):
        assert list(visible(a)) == list(visible(b))
        assert a.notes_slide.notes_text_frame.text == b.notes_slide.notes_text_frame.text


def test_reject_invalid_input_and_overwrite(tmp_path):
    dest = tmp_path / "bad.pptx"
    for raw in (b"{}", b"{", (FIX / "sample.json").read_bytes()):
        with pytest.raises(ValidationError):
            build_deck(raw, dest)
        assert not dest.exists()
    dest.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        build_deck((FIX / "sample.json").read_bytes(), dest, preview=True)
    assert dest.read_bytes() == b"existing"


def test_verification_failures(built, tmp_path):
    path, specs = built
    deck = Presentation(path)
    expected = [list(visible(s)) for s in deck.slides]
    dest = tmp_path / "broken.pptx"
    with pytest.raises(FileNotFoundError):
        verify(dest, specs, expected)
    dest.write_bytes(b"not a zip")
    with pytest.raises(BadZipFile):
        verify(dest, specs, expected)
    with pytest.raises(ValueError, match="count"):
        verify(path, specs[:-1], expected)
    with pytest.raises(ValueError, match="order"):
        verify(path, specs[::-1], expected)
    deck.slides[0].notes_slide.notes_text_frame.text = "changed"
    deck.save(dest)
    with pytest.raises(ValueError, match="notes"):
        verify(dest, specs, expected)
