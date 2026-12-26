"""Shared slide order and local checks for the 22-slide course assistant deck."""
import json
import re

from pydantic import TypeAdapter, ValidationError

from .schema import LEVELS, SlideSpec, load_inputs

SLOTS = [("explanation", "title"), ("explanation", "objectives"), ("diagram", "architecture")]
SLOTS += [(kind, level) for level in LEVELS for kind in ("mechanism", "code", "application")]
SLOTS += [("table", "comparison")]
SLOTS += [("explanation", t) for t in ("choice", "skill", "process", "checks", "summary", "references")]
SECTIONS = {"A": range(1, 7), "B": range(7, 16), "C": range(16, 23)}
SLIDE = TypeAdapter(SlideSpec)


def specification():
    brief, _, catalog = load_inputs()
    if brief.slide_count != len(SLOTS):
        raise ValueError("The section plan requires a 22-slide brief")
    return dict(schema_version="1.0", brief=brief.model_dump(),
                direct_prerequisites=catalog.lookup(brief.course_id),
                sections={name: [{"id": f"s{i:02}", "type": SLOTS[i-1][0],
                                  "level" if SLOTS[i-1][1] in LEVELS else "topic": SLOTS[i-1][1]}
                                 for i in indexes] for name, indexes in SECTIONS.items()})


def validate_section(spec, name, slides, earlier):
    """Check fields independently so a Hebrew error cannot hide a dependency error."""
    slots = spec["sections"][name]
    errors = []
    if slides is None:
        return [dict(section=name, field="slides", detail=(
            f"Invalid JSON. Do not call submit_section again. After section C resend these "
            f"{len(slots)} slides via repair_sections replacements"))]
    if not isinstance(slides, list) or len(slides) != len(slots):
        return [dict(section=name, field="slides", detail=f"Submit {len(slots)} ordered slides")]
    previous = {s["id"] for s in earlier if s.get("type") == "code"
                and isinstance(s.get("id"), str)}
    for slot, slide in zip(slots, slides, strict=True):
        sid = slot["id"]

        def problem(field, detail, value=None):
            errors.append(dict(section=name, slide=sid, field=field, detail=detail,
                               invalid_value=str(value)[:220]))

        if not isinstance(slide, dict):
            problem("slide", "Replace malformed slide object", slide)
            continue
        for field, expected in slot.items():
            if slide.get(field) != expected:
                problem(field, f"Expected {expected} at this position", slide.get(field))
        try:
            parsed = SLIDE.validate_json(json.dumps(slide))
        except ValidationError as exc:
            for e in exc.errors(include_url=False):
                loc = list(e["loc"])
                if loc and loc[0] == slide.get("type"):
                    loc.pop(0)
                problem(str(loc[0]) if loc else "slide", f"{loc}: {e['msg']}", e["input"])
        else:
            if not 20 <= len(parsed.notes.split()) <= 60:
                problem("notes", "Use 20-60 words", parsed.notes)
        for field, value in slide.items():
            if field == "code":
                continue
            text = json.dumps(value, ensure_ascii=False)
            if re.search("[\u0400-\u04ff\u0600-\u06ff]", text):
                problem(field, "Replace Arabic or Cyrillic letters with Hebrew", value)
            if "<-" in text or "->" in text:
                problem(field, "Use separate content items, or ← between diagram nodes", value)
        sources = slide.get("source_ids")
        if isinstance(sources, list) and any(x not in spec["brief"]["allowed_source_ids"]
                                             for x in sources):
            problem("source_ids", "Use only approved source IDs", sources)
        if slot["type"] == "code":
            deps = slide.get("dependencies")
            if isinstance(deps, list) and any(not isinstance(x, str) or x not in previous
                                               for x in deps):
                problem("dependencies", f"Keep genuine dependencies on earlier code IDs "
                        f"{sorted(previous)}. Documentation belongs in source_ids.", deps)
            for field, expected in (("input", spec["brief"]["course_id"]),
                                    ("expected_output", spec["direct_prerequisites"])):
                if slide.get(field) != expected:
                    problem(field, f"Expected {expected} from the catalog", slide.get(field))
            if slide.get("id") == sid and slide.get("type") == "code":
                previous.add(sid)
    return errors
