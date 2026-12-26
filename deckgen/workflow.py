"""Bounded offline builds. Only the host selects the root and repair function."""
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from typing import Callable
from uuid import uuid4

from .builder import build_deck
from .catalog import ROOT
from .paths import UnsafePath, development_dir, directory, output_path, spec_path
from .validate import check_outline, inspect_deck

MAX_CORRECTIONS = 2
# Per run, counting tool turns, repairs and one possible HTTP 503 retry.
MAX_REQUESTS = 14


@dataclass(frozen=True)
class Draft:
    raw: bytes
    output_name: str = "presentation.pptx"
    title_offset_pt: int = 0


def repair_local(draft: Draft, errors: list[dict]) -> Draft | None:
    """Only apply deterministic changes. Never invent missing academic material."""
    rules = {e["rule"] for e in errors}
    if "output_path" in rules:
        return replace(draft, output_name="presentation.pptx")
    if draft.title_offset_pt and any(e["rule"] == "bounds" and e["shape"] == "title"
                                     for e in errors):
        return replace(draft, title_offset_pt=0)
    return None


def _write(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def _changes(previous, current):
    if previous is None:
        return ["Initial build"]
    changes = []
    if previous.raw != current.raw:
        changes.append("Revised outline (see frozen specifications)")
    if previous.output_name != current.output_name:
        changes.append("Replaced invalid output name")
    if previous.title_offset_pt != current.title_offset_pt:
        changes.append(f"Title offset changed to {current.title_offset_pt} pt")
    return changes or ["Retried without changes"]


def evaluate_attempt(root, outputs, reports, attempt, draft, previous, *, frozen=False,
                     extra_checks=None):
    """Freeze, check, render and persist one attempt for either controller."""
    folder = directory(outputs, str(attempt))
    evidence = directory(reports, str(attempt))
    if frozen:
        if spec_path(folder, "outline.json").read_bytes() != draft.raw:
            raise ValueError("Frozen outline does not match submitted bytes")
    else:
        _write(folder / "outline.json", draft.raw)
    outline, checks = check_outline(draft.raw)
    if outline is not None and extra_checks is not None:
        extra_checks(outline, checks)
    target = None
    try:
        target = output_path(folder, draft.output_name)
    except UnsafePath as exc:
        checks.issue("output_path", str(exc))
    if not checks.errors:
        try:
            build_deck(draft.raw, target, title_offset_pt=draft.title_offset_pt)
        except Exception as exc:
            checks.issue("build", f"Rendering failed ({type(exc).__name__})")
        else:
            checks = inspect_deck(draft.raw, target)
    record = dict(attempt=attempt, **checks.report(),
                  changes=_changes(previous, draft),
                  spec_sha256=sha256(draft.raw).hexdigest(),
                  title_offset_pt=draft.title_offset_pt,
                  path=(target.relative_to(root.resolve()).as_posix()
                        if target and target.is_file() else None))
    _write(evidence / "checks.json", json.dumps(
        record, ensure_ascii=False, indent=2).encode("utf-8"))
    return record


def run(draft: Draft, *, root: Path = ROOT,
        repair: Callable[[Draft, list[dict]], Draft | None] = repair_local) -> dict:
    """Run once and allow at most two repairs. Each report precedes its retry."""
    run_id = uuid4().hex
    outputs = development_dir(root, "outputs", run_id)
    reports = development_dir(root, "reports", run_id)
    history = []
    previous = None
    for attempt in range(MAX_CORRECTIONS + 1):
        record = evaluate_attempt(root, outputs, reports, attempt, draft, previous)
        history.append(record)
        if record["passed"]:
            status = "passed"
            break
        if attempt == MAX_CORRECTIONS:
            status = "exhausted"
            break
        revised = repair(draft, [e.copy() for e in record["errors"]])
        if revised is None:
            status = "unresolved"
            break
        previous, draft = draft, revised
    result = dict(run_id=run_id, status=status, corrections=len(history)-1,
                  attempts=history, remaining=history[-1]["errors"])
    _write(reports / "summary.json", json.dumps(
        result, ensure_ascii=False, indent=2).encode("utf-8"))
    return result


def run_from_file(run_dir: Path, relative_spec: str, output_name: str, *, root=ROOT):
    """Both directories are trusted host inputs. Only the two names are external."""
    raw = spec_path(run_dir, relative_spec).read_bytes()
    return run(Draft(raw, output_name), root=root)
