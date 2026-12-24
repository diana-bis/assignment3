"""Offline rendering and semantic round-trip checks. No model imports."""
from pathlib import Path, PureWindowsPath
from typing import Literal
from zipfile import ZipFile

from pptx import Presentation
from pptx.util import Inches, Pt
from pydantic import Field

from .catalog import Record
from .layouts import H, W, add_slide
from .paths import UnsafePath, directory, output_path
from .schema import SlideSpec, load_inputs, validate_outline


class Preview(Record):
    """Explicit layout smoke test, never a complete submission."""
    schema_version: Literal["1.0"]
    slides: list[SlideSpec] = Field(min_length=1, max_length=3)


def visible(slide):
    """Capture named text boxes and all native table cells in drawing order."""
    for shape in slide.shapes:
        if shape.has_table:
            yield shape.name, tuple(cell.text for cell in shape.table.iter_cells())
        elif shape.has_text_frame and shape.text:
            yield shape.name, shape.text


def verify(path, specs, expected):
    """Check the on-disk package, slide identity, text and actual notes."""
    with ZipFile(path) as package:
        if package.testzip() is not None:
            raise ValueError("Damaged PowerPoint package")
    reopened = Presentation(path)
    if len(reopened.slides) != len(specs):
        raise ValueError("Slide count mismatch")
    for slide, spec, snapshot in zip(reopened.slides, specs, expected, strict=True):
        actual = list(visible(slide))
        if (slide._element.cSld.get("name") != spec.id or
                ("title", spec.title) not in actual or actual != snapshot):
            raise ValueError(f"{spec.id}: order or visible content mismatch")
        if not slide.has_notes_slide or slide.notes_slide.notes_text_frame.text != spec.notes:
            raise ValueError(f"{spec.id}: speaker notes mismatch")
    return len(reopened.slides)


def build_deck(raw: bytes | str, destination: Path, *, preview=False,
               title_offset_pt: int = 0, reviewed: bool = False) -> dict:
    """Build from JSON with a trusted caller-selected destination, saved once."""
    urls = None
    if preview:
        deck = Preview.model_validate_json(raw)
    else:
        brief, registry, catalog = load_inputs()
        deck = validate_outline(raw, brief, registry, catalog)
        if reviewed:
            urls = {s.id: str(s.url) for s in registry.sources}
    destination = Path(destination)
    # Unlike external filenames, local host destinations can include a trusted
    # directory. Reject traversal and redirected components before any write.
    win = PureWindowsPath(destination)
    if (".." in win.parts or win.drive.startswith("\\")
            or (win.drive and not win.root) or (win.root and not win.drive and not destination.is_absolute())):
        raise UnsafePath("Unsafe local destination")
    base = destination.parent
    while not base.exists() and base != base.parent:
        base = base.parent
    if base.is_symlink() or base.is_junction():
        raise UnsafePath("Redirected local directory")
    parent = directory(base, *destination.parent.relative_to(base).parts)
    if destination.exists():
        raise FileExistsError(destination)
    output_path(parent, destination.name)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs.core_properties.title = deck.slides[0].title
    snapshots = []
    for i, spec in enumerate(deck.slides, 1):
        slide = add_slide(prs, spec, i, deck.slides, reviewed_urls=urls)
        if i == 1 and title_offset_pt:
            title = next(shape for shape in slide.shapes if shape.name == "title")
            title.left += Pt(title_offset_pt)
        snapshots.append(list(visible(slide)))
    with destination.open("xb") as stream:
        prs.save(stream)
    count = verify(destination, deck.slides, snapshots)
    return {"status": "preview" if preview else "verified", "path": str(destination),
            "slide_count": count, "checks": ["package", "order", "titles", "text", "notes"]}
