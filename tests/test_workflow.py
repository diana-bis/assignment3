import json
from dataclasses import replace

from deckgen import workflow
from deckgen.catalog import ROOT
from deckgen.demos import demonstrate
from deckgen.workflow import Draft, run, run_from_file

FIX = ROOT / "tests/fixtures"
RAW = (FIX / "outline.json").read_bytes()


def test_three_demonstrations(tmp_path):
    results = demonstrate(tmp_path)
    for case, rule in [("missing_level", "outline"), ("invalid_path", "output_path"),
                       ("outside_shape", "bounds")]:
        result = results[case]
        assert result["status"] == "passed" and result["corrections"] == 1
        first, last = result["attempts"]
        assert not first["passed"] and last["passed"] and last["slide_count"] == 22
        assert first["errors"][0]["rule"] == rule
        assert last["changes"] != first["changes"]
        output = tmp_path / "outputs" / "development" / result["run_id"]
        reports = tmp_path / "reports" / "development" / result["run_id"]
        assert not (tmp_path / "outputs" / result["run_id"]).exists()
        assert not (tmp_path / "reports" / result["run_id"]).exists()
        assert json.loads((reports / "0/checks.json").read_bytes()) == first
        assert json.loads((reports / "1/checks.json").read_bytes()) == last
        assert json.loads((reports / "summary.json").read_bytes()) == result
        assert (tmp_path / last["path"]).is_file()
        if case == "missing_level":
            assert "graph: missing" in first["errors"][0]["detail"]
            assert len(json.loads((output / "0/outline.json").read_bytes())["slides"]) == 22
            assert first["spec_sha256"] != last["spec_sha256"]
            assert first["path"] is None
        elif case == "invalid_path":
            assert not (output / "outside.pptx").exists()
            assert not list((output / "0").glob("*.pptx"))
        else:
            assert first["errors"][0]["slide"] == "s1"
            assert "right" in first["errors"][0]["detail"]
            assert (tmp_path / first["path"]).exists()


def test_persistent_failure(tmp_path):
    def bad_repair(draft, errors):
        return replace(draft, title_offset_pt=draft.title_offset_pt + 1)
    result = run(Draft(RAW, title_offset_pt=110), root=tmp_path, repair=bad_repair)
    assert result["status"] == "exhausted" and result["corrections"] == 2
    assert result["remaining"][0]["rule"] == "bounds"
    assert len(result["attempts"]) == 3
    assert all(not a["passed"] for a in result["attempts"])


def test_false_success(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "build_deck", lambda *a, **kw: {"status": "verified"})
    result = run(Draft(RAW), root=tmp_path)
    assert result["status"] == "unresolved"
    assert result["remaining"][0]["rule"] == "package"


def test_no_guess_for_unrecoverable_outline(tmp_path):
    result = run(Draft(b"{}"), root=tmp_path)
    assert result["status"] == "unresolved"
    assert result["corrections"] == 0


def test_two_different_repairs(tmp_path):
    result = run(Draft(RAW, "../outside.pptx", 110), root=tmp_path)
    assert result["status"] == "passed" and result["corrections"] == 2
    assert not result["remaining"]


def test_clean_run(tmp_path):
    result = run_from_file(FIX, "outline.json", "deck.pptx", root=tmp_path)
    assert result["status"] == "passed" and result["corrections"] == 0
    assert result["attempts"][0]["path"].endswith("/deck.pptx")


def test_default_cli_output_preserves_final(tmp_path, monkeypatch, capsys):
    from deckgen import local

    final = tmp_path / "outputs" / "final" / "presentation.pptx"
    final.parent.mkdir(parents=True)
    final.write_bytes(b"approved")
    monkeypatch.setattr(local, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["deckgen.local", "--spec", str(FIX / "sample.json"),
                                     "--preview"])
    local.main()
    result = json.loads(capsys.readouterr().out)
    files = list((tmp_path / "outputs" / "development").glob("*/presentation.pptx"))
    assert len(files) == 1 and str(files[0]) == result["path"]
    assert final.read_bytes() == b"approved"
