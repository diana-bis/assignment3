"""Real Deep Agents runs with a scripted local chat model and no credentials."""
import json
import socket
from hashlib import sha256

import pytest
from langchain_core.messages import ToolMessage
from langsmith import tracing_context

from deckgen import workflow
from deckgen.deck_model import DeckScript, READS, SKILL
from deckgen.presentation import PresentationRun, ProtocolError, stage
from deckgen.schema import load_inputs
from deckgen.scripted_outline import compose
from deckgen.validate import inspect_deck


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)

    def deny(*args, **kwargs):
        pytest.fail("Unexpected network request")

    monkeypatch.setattr(socket.socket, "connect", deny)
    with tracing_context(enabled=False):
        yield


def test_clean_and_repaired_match(tmp_path):
    hashes = []
    for scenario, corrections in [("clean", 0), ("repair", 1)]:
        job = PresentationRun(root=tmp_path, scenario=scenario)
        result = job.execute()
        assert result["status"] == "passed" and result["mode"] == "scripted"
        assert result["corrections"] == corrections
        assert result["requests"] == 6 + corrections
        path = tmp_path / result["path"]
        raw = path.with_name("outline.json").read_bytes()
        hashes.append(sha256(raw).hexdigest())
        assert inspect_deck(raw, path).report()["passed"]
        assert result["attempts"][-1]["slide_count"] == 22
        trace = [json.loads(line) for line in (job.reports / "trace.jsonl").read_text(
            encoding="utf-8").splitlines()]
        assert {e["path"] for e in trace if e.get("name") == "read_file"} == set(READS)
        calls = [e["name"] for e in trace if e["event"] == "tool"]
        assert calls[:5] == ["read_file"] * 5
        assert calls[5:] == ["write_todos"] + ["save_outline"] * (1+corrections) + [
            "build_deck", "write_todos"]
        assert trace[-2]["code_rtl_flags"] == ["0"]
        assert trace[-2]["fonts"] == ["Consolas"] and trace[-2]["minimum_pt"] >= 16
        assert trace[-2]["code_blocks"] == 4
        if corrections:
            assert "catalog mismatch" in result["attempts"][0]["errors"][0]["detail"]
            assert (job.reports / "0/checks.json").exists()
            assert json.loads((job.outputs / "0/outline.json").read_bytes())["slides"][4][
                "expected_output"] == []
        with pytest.raises(ProtocolError):
            job.execute()
    assert hashes[0] == hashes[1]
    for section in ("outputs", "reports"):
        development = tmp_path / section / "development"
        assert list((tmp_path / section).iterdir()) == [development]
        assert len(list(development.iterdir())) == 2


def test_persistent_content_error(tmp_path):
    job = PresentationRun(root=tmp_path, scenario="persistent")
    result = job.execute()
    assert result["status"] == "exhausted" and result["corrections"] == 2
    assert len(result["attempts"]) == 3 and result["remaining"]
    assert not list(job.outputs.rglob("*.pptx"))
    assert all((job.reports / str(i) / "checks.json").exists() for i in range(3))


def test_budget(tmp_path, monkeypatch):
    with pytest.raises(ValueError):
        PresentationRun(root=tmp_path, budget=11)
    monkeypatch.setattr(DeckScript, "decide", lambda self, messages: [
        ("read_file", {"file_path": SKILL})])
    result = PresentationRun(root=tmp_path).execute()
    assert result["requests"] == 10 and result["status"] == "request_limit"
    assert not result["path"]


def test_no_acceptance_without_skill_or_build(tmp_path, monkeypatch):
    monkeypatch.setattr(DeckScript, "decide", lambda self, messages: [])
    job = PresentationRun(root=tmp_path)
    assert job.execute()["status"] == "rejected"
    with pytest.raises(ProtocolError):
        job._save(b"{}")


def test_declared_success_without_file(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "build_deck", lambda *args, **kwargs: {"status": "verified"})
    result = PresentationRun(root=tmp_path).execute()
    assert result["status"] == "unresolved"
    assert result["remaining"][0]["rule"] == "package"


def test_duplicate_build_rejected(tmp_path, monkeypatch):
    original = DeckScript.decide

    def repeat(self, messages):
        if any(isinstance(m, ToolMessage) and m.name == "build_deck" for m in messages):
            return [("build_deck", dict(spec_path="0/outline.json", output_name="presentation.pptx"))]
        return original(self, messages)

    monkeypatch.setattr(DeckScript, "decide", repeat)
    run = PresentationRun(root=tmp_path)
    result = run.execute()
    assert result["status"] == "rejected" and not result["path"]
    assert len(list(run.outputs.rglob("*.pptx"))) == 1


@pytest.mark.parametrize("name", ["task", "execute", "write_file", "edit_file"])
def test_deny_extra_tools(name):
    with pytest.raises(RuntimeError):
        DeckScript(events=[]).bind_tools([{"name": name}])


def test_staging_and_dynamic_brief(tmp_path):
    stage(tmp_path)
    assert {"/"+p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*")
            if p.is_file()} == set(READS)
    brief, registry, catalog = load_inputs()
    snippets = json.loads((tmp_path / "inputs/examples.json").read_bytes())
    for count in range(20, 25):
        brief.slide_count = count
        brief.goals = ["מטרת לימוד לדוגמה"]
        data = compose(brief, registry, catalog, snippets)
        assert len(data["slides"]) == count
        assert data["slides"][1]["content"] == brief.goals


def test_changed_skill_threshold_affects_verdict(tmp_path, monkeypatch):
    def stricter(workspace):
        stage(workspace)
        skill = workspace / SKILL.lstrip("/")
        skill.write_text(skill.read_text(encoding="utf-8").replace(
            "Code minimum pt: 16", "Code minimum pt: 24"), encoding="utf-8")

    monkeypatch.setattr("deckgen.presentation.stage", stricter)
    job = PresentationRun(root=tmp_path)
    result = job.execute()
    assert result["status"] == "rejected" and result["path"] is None
    assert job.events[-2]["reason"] == "Code below the Skill minimum"


def test_reject_unapproved_read(tmp_path, monkeypatch):
    monkeypatch.setattr(DeckScript, "decide", lambda self, messages: [
        ("read_file", {"file_path": "/../not-staged.txt"})])
    job = PresentationRun(root=tmp_path)
    assert job.execute()["status"] == "rejected"
    assert not job.reads
