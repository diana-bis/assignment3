"""Reproducible offline failures using the approved 22-slide test fixture."""
from dataclasses import replace
import json
from pathlib import Path

from .catalog import ROOT
from .workflow import Draft, run


def demonstrate(root: Path = ROOT) -> dict:
    raw = (ROOT / "tests/fixtures/outline.json").read_bytes()
    data = json.loads(raw)
    for slide in data["slides"]:
        if slide.get("level") == "graph":
            slide["level"] = "blocks"

    def restore_graph(draft, errors):
        # Only this demonstration has a known-good source for the missing slides.
        if any("graph: missing" in e["detail"] for e in errors):
            return replace(draft, raw=raw)
        return None

    missing = run(Draft(json.dumps(data, ensure_ascii=False).encode("utf-8")),
                  root=root, repair=restore_graph)
    unsafe = run(Draft(raw, "../outside.pptx"), root=root)
    if (root / "outputs" / "development" / unsafe["run_id"] / "outside.pptx").exists():
        raise RuntimeError("Unexpected write outside the attempt folder")
    layout = run(Draft(raw, title_offset_pt=100), root=root)
    return {"missing_level": missing, "invalid_path": unsafe, "outside_shape": layout}
