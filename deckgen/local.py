"""Command line entry point for local builds from trusted files."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from .builder import build_deck
from .catalog import ROOT
from .paths import development_dir


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--preview", action="store_true", help="1–3 slides, layout test only")
    args = parser.parse_args()
    output = args.output or development_dir(ROOT, "outputs", uuid4().hex) / "presentation.pptx"
    print(json.dumps(build_deck(args.spec.read_bytes(), output, preview=args.preview)))


if __name__ == "__main__":
    main()
