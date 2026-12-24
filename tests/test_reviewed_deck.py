"""The reviewed edition must rebuild without provider configuration."""
import os
import subprocess
import sys
from zipfile import ZipFile

from lxml import etree

from deckgen.catalog import ROOT


def test_reviewed_deck_offline(tmp_path):
    env = os.environ.copy()
    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY"):
        env.pop(key, None)
    guard = """
import runpy, sys
from pathlib import Path
def offline(event, args):
    if event == "socket.connect" or (event == "open" and Path(str(args[0])).name == ".env"):
        raise RuntimeError(event)
sys.addaudithook(offline)
runpy.run_module("scripts.reviewed_deck", run_name="__main__")
assert "deckgen.gemini" not in sys.modules
"""
    subprocess.run([sys.executable, "-B", "-c", guard, str(tmp_path)],
                   env=env, cwd=ROOT, check=True)
    original = ROOT / "outputs/phase5b/corrected/presentation.pptx"
    with ZipFile(original) as expected, ZipFile(tmp_path / original.name) as actual:
        for name in expected.namelist():
            if name.startswith(("ppt/slides/", "ppt/notesSlides/")):
                assert etree.tostring(etree.fromstring(actual.read(name)), method="c14n") == (
                    etree.tostring(etree.fromstring(expected.read(name)), method="c14n"))
