"""Validate the synthetic course graph and answer direct prerequisite queries."""
from pathlib import Path
from graphlib import TopologicalSorter, CycleError
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CourseId = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,5}[0-9]{3}$")]
Hebrew = Annotated[str, StringConstraints(pattern="[א-ת]")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Course(Record):
    id: CourseId
    name: Hebrew
    credits: int = Field(gt=0)
    prerequisites: list[CourseId]


class Catalog(Record):
    courses: list[Course] = Field(min_length=1)

    @model_validator(mode="after")
    def check_graph(self) -> Self:
        graph = {c.id: c.prerequisites for c in self.courses}
        if len(graph) != len(self.courses):
            raise ValueError("Duplicate course ID")
        for key, deps in graph.items():
            if len(set(deps)) != len(deps) or set(deps).difference(graph):
                raise ValueError(f"Repeated or unknown prerequisite for {key}")
        try:
            TopologicalSorter(graph).prepare()
        except CycleError as exc:
            raise ValueError("Prerequisite cycle") from exc
        return self

    def lookup(self, course_id: str) -> list[str]:
        """Return direct IDs in catalog order. Unknown IDs raise KeyError."""
        return list({c.id: c.prerequisites for c in self.courses}[course_id])


def load_catalog() -> Catalog:
    return Catalog.model_validate_json((DATA / "courses.json").read_bytes())
