"""JSON contracts. Use validate_inputs and validate_outline for cross-file rules."""
import json
import re
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import TypeAdapter, Field, HttpUrl, StringConstraints, model_validator

from .catalog import DATA, ROOT, Catalog, CourseId, Hebrew, Record, load_catalog

Text = Annotated[str, StringConstraints(min_length=1)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]*$")]
Level = Literal["blocks", "graph", "agent", "deep"]
LEVELS = ("blocks", "graph", "agent", "deep")
Topic = Literal["title", "objectives", "architecture", "comparison", "choice",
                "skill", "process", "checks", "summary", "references"]
REQUIRED = {"objectives", "architecture", "comparison", "process", "references"}


class Source(Record):
    id: Identifier
    title: Text
    url: HttpUrl
    type: Literal["course_lab", "official_docs"]
    checked_on: date
    provenance: Literal["original", "adapted", "new"]


class Registry(Record):
    sources: list[Source] = Field(min_length=1)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len({s.id for s in self.sources}) != len(self.sources):
            raise ValueError("Duplicate source ID")
        return self


class Brief(Record):
    audience: Hebrew
    goals: list[Hebrew] = Field(min_length=1)
    scenario: Hebrew
    question: Hebrew
    course_id: CourseId
    language: Literal["he"]
    slide_count: int = Field(ge=20, le=24)
    allowed_source_ids: list[Identifier] = Field(min_length=1)


class Slide(Record):
    id: Identifier
    title: Hebrew
    content: list[Hebrew] = Field(min_length=1)
    notes: Hebrew
    source_ids: list[Identifier] = Field(min_length=1)

    @model_validator(mode="after")
    def check_text(self) -> Self:
        if re.search(r"\b(TODO|TBD|FIXME|placeholder|lorem ipsum)\b|להשלים כאן",
                     self.model_dump_json(), re.I):
            raise ValueError(f"{self.id}: placeholder")
        return self


class General(Slide):
    type: Literal["explanation", "diagram", "table", "divider"]
    topic: Topic


class Mechanism(Slide):
    type: Literal["mechanism"]
    level: Level
    api: list[Text] = Field(min_length=1)
    transition: Hebrew


class Example(Slide):
    type: Literal["code"]
    level: Level
    code: Text
    dependencies: list[Identifier]
    input: CourseId
    expected_output: list[CourseId]
    output_kind: Literal["measured", "illustrative"]
    provenance: Literal["adapted", "new"]

    @model_validator(mode="after")
    def syntax(self) -> Self:
        try:
            compile(self.code, self.id, "exec")
        except (SyntaxError, ValueError) as exc:
            raise ValueError(f"{self.id}: invalid Python") from exc
        return self


class Application(Slide):
    type: Literal["application"]
    level: Level
    limitation: Hebrew
    use_case: Hebrew
    # Shown in the comparison table. Optional so earlier outlines remain readable.
    saves: Hebrew | None = None
    developer: Hebrew | None = None


SlideSpec = Annotated[General | Mechanism | Example | Application,
                      Field(discriminator="type")]


class Outline(Record):
    schema_version: Literal["1.0"]
    slides: list[SlideSpec] = Field(min_length=20, max_length=24)

    @model_validator(mode="after")
    def coverage(self) -> Self:
        if len({s.id for s in self.slides}) != len(self.slides):
            raise ValueError("Duplicate slide ID")
        topics = {s.topic: s.type for s in self.slides
                  if isinstance(s, General) and s.type != "divider"}
        if missing := REQUIRED - topics.keys():
            raise ValueError(f"Missing topics: {sorted(missing)}")
        if topics["architecture"] != "diagram" or topics["comparison"] != "table":
            raise ValueError("Require architecture diagram and comparison table")
        previous = set()
        for slide in self.slides:
            if isinstance(slide, Example):
                if set(slide.dependencies) - previous:
                    raise ValueError(f"{slide.id}: unknown or forward code dependency")
                previous.add(slide.id)
        for level in LEVELS:
            roles = {s.type for s in self.slides if getattr(s, "level", None) == level}
            if missing := {"mechanism", "code", "application"} - roles:
                raise ValueError(f"{level}: missing {sorted(missing)}")
        return self

    def note_warnings(self) -> list[str]:
        return [s.id for s in self.slides if s.type != "divider"
                and not 20 <= len(s.notes.split()) <= 60]


def validate_inputs(brief: Brief, registry: Registry, catalog: Catalog) -> None:
    allowed = brief.allowed_source_ids
    if len(set(allowed)) != len(allowed) or set(allowed) - {s.id for s in registry.sources}:
        raise ValueError("Unknown or repeated source in brief")
    if brief.course_id not in {c.id for c in catalog.courses} or not re.search(
            rf"\b{brief.course_id}\b", brief.question):
        raise ValueError("Question and catalog must share the selected course")


def load_inputs() -> tuple[Brief, Registry, Catalog]:
    brief = Brief.model_validate_json((DATA / "brief.json").read_bytes())
    registry = Registry.model_validate_json((DATA / "sources.json").read_bytes())
    catalog = load_catalog()
    validate_inputs(brief, registry, catalog)
    return brief, registry, catalog


def validate_outline(raw: str | bytes, brief: Brief, registry: Registry,
                     catalog: Catalog) -> Outline:
    validate_inputs(brief, registry, catalog)
    outline = Outline.model_validate_json(raw)
    if len(outline.slides) != brief.slide_count:
        raise ValueError("Slide count differs from brief")
    for slide in outline.slides:
        if set(slide.source_ids) - set(brief.allowed_source_ids):
            raise ValueError(f"{slide.id}: unapproved source")
        if isinstance(slide, Example) and (
            slide.input != brief.course_id or
            slide.expected_output != catalog.lookup(brief.course_id)
        ):
            raise ValueError(f"{slide.id}: catalog mismatch")
    return outline


def export_schemas() -> None:
    """Regenerate portable structural schemas with python -m deckgen.schema."""
    folder = ROOT / "schemas"
    folder.mkdir(exist_ok=True)
    for name, model in (("courses", Catalog), ("brief", Brief), ("sources", Registry),
                        ("slide", SlideSpec), ("outline", Outline)):
        schema = TypeAdapter(model).json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        (folder / f"{name}.schema.json").write_text(
            json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n")


if __name__ == "__main__":
    export_schemas()
