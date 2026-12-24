"""Rebuild the reviewed edition offline with python -m scripts.reviewed_deck NEW_DIRECTORY."""
import json
import sys
from pathlib import Path

from pptx import Presentation

from deckgen.builder import build_deck
from deckgen.catalog import ROOT
from deckgen.validate import check_outline, check_skill, inspect_deck


def render(source, destination):
    raw = source.read_bytes()
    outline, checks = check_outline(raw)
    if outline:
        check_skill(outline, checks)
    if checks.errors:
        raise ValueError(checks.errors)
    registry = json.loads((ROOT / "data/sources.json").read_bytes())
    urls = {item["id"]: item["url"] for item in registry["sources"]}
    target = destination / "presentation.pptx"
    build_deck(raw, target, reviewed=True)
    checks = inspect_deck(raw, target)
    links = [run.hyperlink.address for shape in Presentation(target).slides[-1].shapes
             if shape.name == "content" for para in shape.text_frame.paragraphs
             for run in para.runs if run.hyperlink.address]
    if links != [urls[key] for key in outline.slides[-1].source_ids]:
        raise ValueError("Incorrect bibliography")
    if checks.errors:
        raise ValueError(vars(checks))
    print(json.dumps(dict(**vars(checks), links=len(links), skill="passed")))


if __name__ == "__main__":
    render(ROOT / "outputs/phase5b/corrected/outline.json", Path(sys.argv[1]))
