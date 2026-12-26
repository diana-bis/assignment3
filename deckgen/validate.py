"""Independent inspection of an outline and saved PowerPoint. No builder imports."""
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
from zipfile import ZipFile

from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pydantic import ValidationError

from .catalog import DATA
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


def _problem(checks, sid, field, value, expected, reason, correction):
    """Keep concise structured feedback in both the tool result and the report."""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    if len(str(value)) > 300:
        value = str(value)[:297] + "..."
    checks.errors.append(dict(rule="outline", slide=sid, shape=None, field=field,
                              invalid_value=value, expected=expected, detail=reason,
                              correction=correction))


def _outline_errors(raw, exc, inputs, checks):
    """Collect independent failures even when field errors skip model validators."""
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        data = None
    slides = data.get("slides") if isinstance(data, dict) else None
    if not isinstance(slides, list):
        slides = []
    brief, _, catalog = inputs
    previous = []
    for index, slide in enumerate(slides):
        if not isinstance(slide, dict):
            continue
        sid = slide.get("id") or f"slides[{index}]"
        sources = slide.get("source_ids")
        if isinstance(sources, list):
            for i, source in enumerate(sources):
                if source not in brief.allowed_source_ids:
                    _problem(checks, sid, f"source_ids[{i}]", source, brief.allowed_source_ids,
                             "Unapproved source", "Cite an allowed ID from the brief.")
        if slide.get("type") != "code":
            continue
        deps = slide.get("dependencies")
        if isinstance(deps, list) and any(dep not in previous for dep in deps):
            _problem(checks, sid, "dependencies", deps,
                     f"[] or earlier code slide IDs from {previous}",
                     "Unknown or forward code dependency. Documentation IDs belong in source_ids.",
                     "Retain all genuine earlier code references. Remove documentation keys "
                     "from dependencies and cite them in source_ids when relevant.")
        for field, expected in (("input", brief.course_id),
                                ("expected_output", catalog.lookup(brief.course_id))):
            if field in slide and slide[field] != expected:
                _problem(checks, sid, field, slide[field], expected,
                         f"{sid}: catalog mismatch", "Use the direct prerequisites in catalog order.")
        if isinstance(slide.get("id"), str):
            previous.append(slide["id"])

    errors = (exc.errors(include_url=False) if isinstance(exc, ValidationError)
              else [dict(loc=(), msg=str(exc), input=None)])
    for error in errors:
        loc, reason = error["loc"], error["msg"]
        if not loc and checks.errors and any(part in reason for part in (
                "unknown or forward code dependency", "catalog mismatch", "unapproved source")):
            continue
        sid = None
        if len(loc) > 1 and loc[0] == "slides" and isinstance(loc[1], int):
            slide = slides[loc[1]]
            loc = loc[2:]
            if isinstance(slide, dict):
                sid = slide.get("id") or f"slides[{error['loc'][1]}]"
                if loc and loc[0] == slide.get("type"):
                    loc = loc[1:]
        field = "".join(f"[{x}]" if isinstance(x, int) else "." + x for x in loc).lstrip(".")
        hebrew = "[א-ת]" in reason
        _problem(checks, sid, field or "outline", error.get("input"),
                 "Text containing at least one Hebrew letter [א-ת]" if hebrew else reason,
                 reason, "Add a Hebrew explanation while retaining English names and IDs."
                 if hebrew else "Follow outline.schema.json and the brief for this field.")


def check_skill(outline, checks):
    """Enforce reviewed examples and teaching requirements before live rendering."""
    for slide in outline.slides:
        # The interface row holds about 56 Consolas characters at 21 pt.
        if slide.type == "mechanism" and len("   ".join(slide.api)) > 56:
            checks.issue("skill_api", "Keep only the 2-3 main API names", slide.id)
    for sid in outline.note_warnings():
        checks.issue("skill_notes", "Use 20-60 words in speaker notes", sid)
    api = dict(zip(LEVELS, ("ChatOpenAI", "StateGraph", "create_agent", "create_deep_agent")))

    def require(passed, rule, detail, sid):
        if not passed:
            checks.issue(rule, detail, sid)

    for slide in outline.slides:
        if slide.type == "code":
            expected = (DATA / "examples" / f"{slide.level}.py").read_text(encoding="utf-8")
            if slide.code.strip() != expected.strip():
                checks.issue("skill_code", f"Copy the reviewed {slide.level} example verbatim", slide.id)
        text = " ".join(slide.content)
        if slide.type == "mechanism":
            require(slide.api[0] == api[slide.level], "skill_api",
                    f"List {api[slide.level]} first in api", slide.id)
            if slide.level == "blocks":
                require("@tool" in slide.api, "skill_api", "Include @tool in api", slide.id)
                require("AIMessage" in text and "ToolMessage" in text, "skill_messages",
                        "Explain AIMessage and ToolMessage in content", slide.id)
            if slide.level == "deep":
                require("אצל" in text or "אצי" in text, "skill_delegation",
                        "Explain optional delegation (האצלה) in content", slide.id)
        if slide.type == "application":
            for field in ("saves", "developer"):
                value = getattr(slide, field)
                require(value and len(value) <= 60, f"skill_{field}",
                        f"Write {field} in Hebrew, at most 60 characters", slide.id)


def check_outline(raw):
    """Use the Phase 1 contract, then check additional layout prerequisites."""
    checks = Checks()
    inputs = load_inputs()
    try:
        outline = validate_outline(raw, *inputs)
    except ValueError as exc:
        _outline_errors(raw, exc, inputs, checks)
        return None, checks
    for sid in outline.note_warnings():
        checks.issue("notes_length", "Review notes outside 20-60 words", sid, warning=True)
    for s in outline.slides:
        if s.type == "diagram":
            labels = [part.strip() for line in s.content for part in line.split("←")]
            if not all(labels) or len(labels) > 5:
                checks.issue("diagram", "Expected 1-5 non-empty nodes", s.id)
        if isinstance(s, Example) and len(s.code.splitlines()) > 14:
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
        duties = {s.level: [s.developer, s.saves] for s in slides if isinstance(s, Application)}
        labels = ["אבני בניין", "תזמור", "סוכן", "מסגרת לסוכן"]
        fields["comparison"] = [["מקרה שימוש", "API", "רמה"]] + [
            [uses[level], apis[level], label] for level, label in zip(LEVELS, labels)]
        if all(all(duties[level]) for level in LEVELS):
            fields["comparison"] = [["באחריות המפתח", "מה נחסך", "API", "רמה"]] + [
                [*duties[level], apis[level], label] for level, label in zip(LEVELS, labels)]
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
                          cell=True, api=r > 0 and c == len(row.cells)-2)
        elif shape.has_text_frame:
            found[name] = shape.text
            _text(shape.text_frame, sid, name, checks)
            if name == "code":
                # Consolas is 1.17 em high. Shape bounds alone cannot reveal clipping.
                needed = sum(max((r.font.size.pt for r in p.runs if r.font.size), default=16)
                             * 1.17 * (p.line_spacing or 1) for p in shape.text_frame.paragraphs)
                if needed > shape.height.pt:
                    checks.issue("overflow", "Code is clipped. Shorten content to two items",
                                 sid, name)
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
