"""Independent inspection of an outline and saved PowerPoint. No builder imports."""
from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from zipfile import ZipFile

from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pydantic import ValidationError

from .schema import (Application, Example, LEVELS, Mechanism, load_inputs,
                     validate_outline)


@dataclass
class Checks:
    errors: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    slide_count: int = 0

    def issue(self, rule, detail, slide=None, shape=None, *, warning=False):
        items = self.warnings if warning else self.errors
        items.append(dict(rule=rule, detail=detail, slide=slide, shape=shape))

    def report(self):
        return {**asdict(self), "passed": not self.errors}


def check_outline(raw):
    """Use the Phase 1 contract, then check additional layout prerequisites."""
    checks = Checks()
    try:
        outline = validate_outline(raw, *load_inputs())
    except ValidationError as exc:
        for err in exc.errors(include_input=False, include_url=False):
            loc = ".".join(map(str, err["loc"])) or "outline"
            checks.issue("outline", f"{loc}: {err['msg']}")
        return None, checks
    except ValueError as exc:
        checks.issue("outline", str(exc))
        return None, checks
    for sid in outline.note_warnings():
        checks.issue("notes_length", "Review notes outside 20-60 words", sid, warning=True)
    for s in outline.slides:
        if s.type == "diagram":
            labels = [part.strip() for line in s.content for part in line.split("←")]
            if not all(labels) or len(labels) > 5:
                checks.issue("diagram", "Expected 1-5 non-empty nodes", s.id)
        if isinstance(s, Example) and len(s.code.splitlines()) > 12:
            checks.issue("density", "Review long code block", s.id, warning=True)
        if len(s.content) > 5 or len(" ".join(s.content)) > 220:
            checks.issue("density", "Review dense content", s.id, warning=True)
    return outline, checks


def _text(frame, sid, name, checks, *, cell=False, api=False):
    minimum = 16 if cell else {
        "title": 30, "page": 14, "sources": 14, "section": 14,
        "code": 16, "input": 16, "output": 16,
    }.get(name, 20)
    for p in frame.paragraphs:
        if not p.text:
            continue
        rtl = name != "code" and bool(re.search("[א-ת]", p.text))
        props = p._p.pPr
        if (props is None or props.get("rtl") != ("1" if rtl else "0")
                or p.alignment != (PP_ALIGN.RIGHT if rtl else PP_ALIGN.LEFT)):
            checks.issue("direction", "Expected right RTL" if rtl else "Expected left LTR",
                         sid, name)
        if len(p.text) > (65 if name == "code" else 95):
            checks.issue("line_length", "Review line wrapping", sid, name, warning=True)
        for run in p.runs:
            if not run.text:
                continue
            size = run.font.size
            if size is None or size.pt < minimum:
                checks.issue("font_size", f"Minimum {minimum} pt", sid, name)
            if (name in {"code", "input", "output"} or api) and run.font.name != "Consolas":
                checks.issue("monospace", "Expected Consolas", sid, name)
            if rtl and re.search("[a-zA-Z]", run.text):
                if (run._r.rPr is None or run._r.rPr.get("lang") != "en-US"
                        or not run._r.xpath('./a:rPr/a:rtl[@val="0"]')):
                    checks.issue("mixed_direction", "Expected explicit English run", sid, name)


def _expected(spec, slides):
    """Derive contractual text directly from the input, without rendering it."""
    fields = {"title": spec.title, "sources": "  ·  ".join(spec.source_ids)}
    if spec.type == "diagram":
        nodes = [v.strip() for line in spec.content for v in line.split("←")]
        fields.update({f"node-{i}": v for i, v in enumerate(nodes)})
    else:
        fields["content"] = "\n".join(spec.content)
    if isinstance(spec, Example):
        fields.update(code=spec.code, input=spec.input,
                      output=", ".join(spec.expected_output) or "[]")
    elif isinstance(spec, Mechanism):
        fields.update({"detail-0": "   ".join(spec.api), "detail-1": spec.transition})
    elif isinstance(spec, Application):
        fields.update({"detail-0": spec.limitation, "detail-1": spec.use_case})
    elif spec.type == "table":
        uses = {s.level: s.use_case for s in slides if isinstance(s, Application)}
        apis = {s.level: s.api[0] for s in slides if isinstance(s, Mechanism)}
        labels = ["אבני בניין", "תזמור", "סוכן", "מסגרת לסוכן"]
        fields["comparison"] = [["מקרה שימוש", "API", "רמה"]] + [
            [uses[level], apis[level], label] for level, label in zip(LEVELS, labels)]
    return fields


def _slide(slide, spec, specs, deck, checks):
    sid = spec.id
    if slide._element.cSld.get("name") != sid:
        checks.issue("order", "Unexpected slide ID", sid)
    notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
    if notes is None or notes.text != spec.notes:
        checks.issue("notes", "Missing or changed speaker notes", sid)
    elif any(p.alignment != PP_ALIGN.RIGHT or p._p.pPr.get("rtl") != "1"
             for p in notes.paragraphs if p.text):
        checks.issue("notes_direction", "Expected RTL speaker notes", sid)
    expected = _expected(spec, specs)
    found = {}
    for shape in slide.shapes:
        name = shape.name
        edges = {"left": shape.left, "top": shape.top,
                 "right": deck.slide_width - shape.left - shape.width,
                 "bottom": deck.slide_height - shape.top - shape.height}
        for edge, margin in edges.items():
            if margin < 0:
                checks.issue("bounds", f"{edge} exceeded by {-margin} EMU", sid, name)
        if name in expected and name in found:
            checks.issue("duplicate_shape", "Duplicate named field", sid, name)
        if shape.has_table:
            found[name] = [[cell.text for cell in row.cells] for row in shape.table.rows]
            for r, row in enumerate(shape.table.rows):
                for c, cell in enumerate(row.cells):
                    _text(cell.text_frame, sid, f"{name}[{r},{c}]", checks,
                          cell=True, api=r > 0 and c == 1)
        elif shape.has_text_frame:
            found[name] = shape.text
            _text(shape.text_frame, sid, name, checks)
    for name, value in expected.items():
        if found.get(name) != value:
            checks.issue("content", "Missing or altered text", sid, name)


def inspect_deck(raw: bytes, path: Path) -> Checks:
    """Reopen from disk. A renderer return value is never acceptance evidence."""
    outline, checks = check_outline(raw)
    if checks.errors:
        return checks
    try:
        with ZipFile(path) as archive:
            if archive.testzip():
                raise ValueError("Corrupt ZIP entry")
        deck = Presentation(path)
        checks.slide_count = len(deck.slides)
        if deck.slide_width * 9 != deck.slide_height * 16:
            checks.issue("aspect", "Expected 16:9")
        if checks.slide_count != len(outline.slides):
            checks.issue("count", f"Expected {len(outline.slides)} slides")
        for slide, spec in zip(deck.slides, outline.slides):
            _slide(slide, spec, outline.slides, deck, checks)
    except Exception as exc:
        # Malformed packages can fail at any point during lazy XML parsing.
        checks.issue("package", f"Inspection failed ({type(exc).__name__})")
    return checks
