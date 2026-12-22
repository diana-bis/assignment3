from pathlib import Path

import pytest

from deckgen.paths import UnsafePath, directory, output_path, spec_path


def test_direct_builder_cannot_traverse(tmp_path):
    from deckgen.builder import build_deck
    from deckgen.catalog import ROOT

    raw = (ROOT / "tests/fixtures/sample.json").read_bytes()
    with pytest.raises(UnsafePath):
        build_deck(raw, tmp_path / "nested" / ".." / "outside.pptx", preview=True)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("name", [
    "../outside.pptx", r"..\outside.pptx", "/abs.pptx", r"C:\abs.pptx",
    "C:relative.pptx", r"\\host\share\a.pptx", "nested/a.pptx", "foo:bar.pptx",
    "file.pptx:stream", "NUL.pptx", "com1.pptx", "deck.pptx.", " .pptx",
    "file.txt", ".pptx", "", "file.pptx ", "x\x00.pptx",
])
def test_unsafe_names(tmp_path, name):
    with pytest.raises(UnsafePath):
        output_path(tmp_path, name)
    assert not list(tmp_path.iterdir())


def test_safe_and_existing(tmp_path):
    file = output_path(tmp_path, "deck.pptx")
    file.write_bytes(b"original")
    with pytest.raises(UnsafePath):
        output_path(tmp_path, "deck.pptx")
    assert file.read_bytes() == b"original"
    spec = directory(tmp_path, "inputs") / "outline.json"
    spec.write_text("{}")
    assert spec_path(tmp_path, "inputs/outline.json") == spec


@pytest.mark.parametrize("name", ["../outside.json", "a/../../file.json", r"C:\file.json",
                                  "/file.json", "file.json:stream", "deck.pptx"])
def test_invalid_spec(tmp_path, name):
    directory(tmp_path, "a")
    with pytest.raises(UnsafePath):
        spec_path(tmp_path, name)


def test_resolved_escape(tmp_path, monkeypatch):
    # Simulate redirected resolution on Windows without requiring link privileges.
    real = Path.resolve
    def resolve(path, *args, **kwargs):
        if path.name in {"link.pptx", "inputs"}:
            return tmp_path.parent / path.name
        return real(path, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", resolve)
    with pytest.raises(UnsafePath):
        output_path(tmp_path, "link.pptx")
    with pytest.raises(UnsafePath):
        spec_path(tmp_path, "inputs/outline.json")
    with pytest.raises(UnsafePath):
        directory(tmp_path, "inputs")
