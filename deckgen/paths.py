"""Restrict caller-supplied names to controller-owned directories."""
import ntpath
import re
from pathlib import Path


class UnsafePath(ValueError):
    """The requested path cannot be used inside this run."""


def _check_name(name: str) -> None:
    if (not isinstance(name, str) or not name or name in {".", ".."}
            or name != name.strip() or name.endswith(".")
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or ntpath.isreserved(name)):
        raise UnsafePath("Invalid or reserved filename")


def _child(parent: Path, name: str) -> Path:
    _check_name(name)
    candidate = parent / name
    if (candidate.is_symlink() or candidate.is_junction()
            or candidate.resolve().parent != parent.resolve(strict=True)):
        raise UnsafePath("Link or directory escape")
    return candidate


def directory(root: Path, *names: str) -> Path:
    """Create one component at a time, rejecting redirected ancestors."""
    parent = root.resolve(strict=True)
    for name in names:
        parent = _child(parent, name)
        parent.mkdir(exist_ok=True)
    return parent


def development_dir(root: Path, section: str, *names: str) -> Path:
    """Keep automatic runs separate from approved evidence and final exports."""
    if section not in {"outputs", "reports"}:
        raise UnsafePath("Expected outputs or reports")
    return directory(root, section, "development", *names)


def output_path(folder: Path, name: str) -> Path:
    target = _child(folder, name)
    if target.suffix.lower() != ".pptx" or target.exists():
        raise UnsafePath("Expected a new .pptx file")
    return target


def spec_path(run: Path, relative: str) -> Path:
    """Only relative JSON files within an existing, trusted run directory."""
    parent = run.resolve(strict=True)
    for part in re.split(r"[/\\]", relative):
        parent = _child(parent, part)
    if parent.suffix.lower() != ".json" or not parent.is_file():
        raise UnsafePath("Expected an existing JSON specification")
    return parent
