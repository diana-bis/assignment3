"""Immutable section versions, targeted repairs and deterministic assembly."""
import json
import re
from copy import deepcopy
from hashlib import sha256

from .paths import directory
from .section_validation import SECTIONS, specification, validate_section
from .validate import check_outline
from .workflow import MAX_CORRECTIONS


class SectionError(ValueError):
    """Invalid tool sequence or an edit outside the reported failures."""


def write(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False))


def trim_closers(raw):
    """Split off stray closing brackets after one complete JSON value.

    Nothing else is tolerated, so slide content is never guessed or altered.
    """
    text = raw.strip()
    try:
        _, end = json.JSONDecoder().raw_decode(text)
    except ValueError:
        return raw, ""
    extra = text[end:].strip()
    return (text[:end], extra) if re.fullmatch(r"[\]}\s]+", extra) else (raw, "")


class Sections:
    def __init__(self, outputs, reports, events):
        self.spec = specification()
        self.outputs = directory(outputs, "sections")
        self.reports = directory(reports, "sections")
        self.events = events
        self.parts = {}
        self.versions = {}
        self.errors = []
        self.round = 0
        self.rebuild = False
        write(self.reports / "specification.json", self.spec)

    @property
    def next_name(self):
        return next((k for k in SECTIONS if k not in self.parts), None)

    def _freeze(self, name, raw):
        path = directory(self.outputs, name) / f"{self.round}.json"
        write(path, raw)
        self.versions[name] = dict(version=self.round, sha256=sha256(path.read_bytes()).hexdigest())
        try:
            self.parts[name] = json.loads(raw)
        except ValueError:
            self.parts[name] = None

    def verify(self, raw):
        """Require the active, immutable section versions to match the built outline."""
        slides = []
        for name in SECTIONS:
            receipt = self.versions[name]
            path = self.outputs / name / f"{receipt['version']}.json"
            data = path.read_bytes()
            if sha256(data).hexdigest() != receipt["sha256"]:
                raise SectionError("Section artifact changed")
            slides.extend(json.loads(data))
        if json.loads(raw) != dict(schema_version="1.0", slides=slides):
            raise SectionError("Assembled outline differs from section receipts")

    def submit(self, name, raw):
        if name not in SECTIONS or name != self.next_name:
            raise SectionError("Submit A, B and C once, in order")
        received = raw
        raw, extra = trim_closers(raw)
        if extra:
            write(directory(self.outputs, name) / f"received-{self.round}.txt", received)
            self.events.append(dict(event="trimmed", section=name, removed=extra))
        self._freeze(name, raw)

    def validate(self, skill_check):
        self.errors = []
        slides = []
        for name, part in self.parts.items():
            issues = validate_section(self.spec, name, part, slides)
            self.errors.extend(issues)
            if isinstance(part, list):
                slides.extend(s for s in part if isinstance(s, dict))
            if self.versions[name]["version"] == self.round:
                path = directory(self.reports, name) / f"{self.round}.json"
                if not path.exists():
                    write(path, dict(**self.versions[name], errors=issues))
                    self.events.append(dict(event="section", section=name,
                                            **self.versions[name], passed=not issues))
        if self.next_name:
            return None
        raw = None
        if all(isinstance(p, list) and all(isinstance(s, dict) for s in p)
               for p in self.parts.values()):
            raw = json.dumps(dict(schema_version="1.0", slides=slides), ensure_ascii=False)
            write(self.outputs / f"combined-{self.round}.json", raw)
            outline, checks = check_outline(raw)
            if outline is not None:
                skill_check(outline, checks)
            for error in checks.errors:
                # Preserve detailed combined-validator feedback, including indexed fields.
                self.errors.append(error)
        write(self.reports / f"combined-{self.round}.json",
              dict(versions=self.versions, errors=self.errors, passed=not self.errors))
        return raw.encode() if raw and not self.errors else None

    def feedback(self):
        # Keep the full tool receipts on disk. Later turns only need compact context.
        context = []
        for part in self.parts.values():
            if isinstance(part, list):
                context.extend({k: s[k] for k in ("id", "title", "level", "api", "source_ids",
                               "transition", "dependencies") if k in s}
                               for s in part if isinstance(s, dict))
        return dict(instruction=self.instruction(), next_section=self.next_name, errors=self.errors, context=context,
                    corrections_left=MAX_CORRECTIONS-self.round,
                    retry=not self.next_name and bool(self.errors) and self.round < MAX_CORRECTIONS)

    def instruction(self):
        """State the single valid next step, so errors do not prompt an early resend."""
        if self.next_name:
            return (f"Submit section {self.next_name} now. Never resend a section. "
                    "Reported errors are repaired together after section C.")
        if self.errors:
            return "Fix all listed errors in one repair_sections call. Never use submit_section."
        return "All sections are accepted. Call build_deck with the returned spec_path."

    def repair(self, raw):
        if self.next_name or not self.errors or self.round >= MAX_CORRECTIONS:
            raise SectionError("No repair permitted")
        self.round += 1
        write(self.outputs / f"repair-{self.round}.json", raw)
        try:
            changes = json.loads(raw)
            if not isinstance(changes, dict):
                raise ValueError
            updated = self._apply(changes)
        except (ValueError, TypeError, KeyError, IndexError):
            self.errors = [e for e in self.errors if e.get("rule") != "repair"]
            self.errors.append(dict(rule="repair", detail="Invalid patch or edit outside failing fields"))
            write(self.reports / f"repair-{self.round}.json", dict(errors=self.errors))
            return False
        for name, part in updated.items():
            self._freeze(name, json.dumps(part, ensure_ascii=False))
        return True

    def _apply(self, changes):
        """Only edit diagnosed fields. Replace a section only after structural failure."""
        updated = {}
        if (set(changes) - {"patches", "replacements"}
                or not isinstance(changes.get("replacements", {}), dict)
                or not isinstance(changes.get("patches", []), list)):
            raise ValueError
        malformed = {e.get("section") for e in self.errors
                     if e.get("field") in ("slides", "slide", "id", "type")}
        for name, part in changes.get("replacements", {}).items():
            if (not isinstance(part, list) or not all(isinstance(s, dict) for s in part)
                    or len(part) != len(SECTIONS.get(name, ())) or name not in SECTIONS
                    or name not in malformed):
                raise ValueError
            updated[name] = part
        fields = {"skill_code": "code", "skill_api": "api", "skill_notes": "notes",
                  "diagram": "content", "skill_messages": "content",
                  "skill_delegation": "content", "skill_saves": "saves",
                  "skill_developer": "developer", "overflow": "content"}
        for edit in changes.get("patches", []):
            sid, field = edit["slide_id"], edit["field"]
            name, index = next(((n, i) for n, slots in self.spec["sections"].items()
                                for i, slot in enumerate(slots) if slot["id"] == sid), (None, None))
            allowed = {fields.get(e.get("rule"), e.get("field", "").split("[")[0])
                       for e in self.errors if e.get("slide") == sid
                       and (e.get("section") == name or e.get("rule") in fields)}
            if not name or not field or field not in allowed:
                raise ValueError
            part = updated.setdefault(name, deepcopy(self.parts[name]))
            if not isinstance(part, list) or not isinstance(part[index], dict):
                raise ValueError
            if edit["value"] is None:
                part[index].pop(field, None)
            else:
                part[index][field] = edit["value"]
        if not updated and not self.rebuild:
            raise ValueError
        # Never drop a valid dependency when removing a bad citation or replacing a section.
        prior = set()
        for name, slots in self.spec["sections"].items():
            for i, slot in enumerate(slots):
                if slot["type"] != "code":
                    continue
                if name in updated and isinstance(self.parts[name], list):
                    old = next((s for s in self.parts[name] if isinstance(s, dict)
                                and s.get("id") == slot["id"]), {})
                    deps = old.get("dependencies")
                    if isinstance(deps, list):
                        genuine = {x for x in deps if isinstance(x, str) and x in prior}
                        revised = updated[name][i].get("dependencies")
                        if not isinstance(revised, list) or not genuine.issubset(revised):
                            raise ValueError
                prior.add(slot["id"])
        return updated
