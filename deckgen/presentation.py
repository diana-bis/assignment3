"""One isolated, offline presentation agent and its host-controlled tool lifecycle."""
import json
import re
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import uuid4

from langchain.agents.middleware import wrap_tool_call
from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langsmith import tracing_context
from pptx import Presentation

from .agent import skill_agent
from .catalog import DATA, ROOT
from .deck_model import DeckScript, READS, SKILL, RequestLimit
from .paths import development_dir, directory, spec_path
from .schema import LEVELS
from .validate import check_outline, inspect_deck
from .workflow import Draft, MAX_CORRECTIONS, evaluate_attempt


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def stage(workspace):
    """Copy only public, reviewed inputs into the model's virtual filesystem."""
    examples = {level: (DATA / "examples" / f"{level}.py").read_text(
        encoding="utf-8").strip() for level in LEVELS}
    for name in READS:
        destination = workspace / name.lstrip("/")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if name == SKILL:
            source = ROOT / "workspace" / name.lstrip("/")
            destination.write_bytes(source.read_bytes())
        elif name.endswith("/examples.json"):
            write_json(destination, examples)
        else:
            destination.write_bytes((DATA / destination.name).read_bytes())


class ProtocolError(RuntimeError):
    pass


class PresentationRun:
    """One instance per run. No agent access to reports, prior runs or secrets."""

    def __init__(self, *, root=ROOT, scenario="clean", budget=10):
        if not 1 <= budget <= 10:
            raise ValueError("Request budget must be 1-10")
        self.root = Path(root).resolve(strict=True)
        self.run_id = uuid4().hex
        self.outputs = development_dir(self.root, "outputs", self.run_id)
        self.reports = development_dir(self.root, "reports", self.run_id)
        self.model = DeckScript(scenario=scenario, budget=budget, events=[])
        self.events = self.model.events
        self.history = []
        self.reads = set()
        self.planned = False
        self.pending = None
        self.previous = None
        self.started = False
        self.lock = Lock()
        self.code_minimum = None

    def _evaluate(self, draft):
        record = evaluate_attempt(self.root, self.outputs, self.reports,
                                  len(self.history), draft, self.previous, frozen=True)
        self.previous = draft
        self.history.append(record)
        self.pending = None
        self.events.append(dict(event="validation", attempt=record["attempt"],
                                passed=record["passed"], errors=record["errors"],
                                slides=record["slide_count"]))
        return dict(passed=record["passed"], errors=record["errors"],
                    retry=not record["passed"] and len(self.history) <= MAX_CORRECTIONS,
                    slide_count=record["slide_count"], path=record["path"])

    def _save(self, raw):
        if (not self.planned or self.reads != set(READS) or self.pending is not None
                or len(self.history) > MAX_CORRECTIONS
                or (self.history and self.history[-1]["passed"])):
            raise ProtocolError("Invalid outline sequence")
        attempt = len(self.history)
        folder = directory(self.outputs, str(attempt))
        path = folder / "outline.json"
        with path.open("xb") as f:
            f.write(raw)
        _, checks = check_outline(raw)
        self.events.append(dict(event="outline", attempt=attempt, passed=not checks.errors,
                                sha256=sha256(raw).hexdigest()))
        if checks.errors:
            return self._evaluate(Draft(raw))
        self.pending = (f"{attempt}/outline.json", sha256(raw).hexdigest())
        return {"passed": True, "spec_path": self.pending[0]}

    def _build(self, name, output_name):
        if not self.pending or name != self.pending[0] or output_name != "presentation.pptx":
            raise ProtocolError("Unexpected or duplicate build")
        raw = spec_path(self.outputs, name).read_bytes()
        if sha256(raw).hexdigest() != self.pending[1]:
            raise ProtocolError("Draft changed after validation")
        self.events.append(dict(event="build_deck", attempt=len(self.history), spec_path=name))
        return self._evaluate(Draft(raw, output_name))

    def initialize(self, workspace):
        """Bind restricted tools to this run's output and evidence directories."""
        stage(workspace)

        @tool
        def save_outline(outline_json: str) -> str:
            """Save a complete JSON outline to the next attempt and return validation feedback."""
            with self.lock:
                return json.dumps(self._save(outline_json.encode("utf-8")))

        @tool
        def build_deck(spec_path: str, output_name: str) -> str:
            """Build the validated draft, reopen the PPTX and return independent checks."""
            with self.lock:
                return json.dumps(self._build(spec_path, output_name))

        @wrap_tool_call
        def observe(request, handler):
            call = request.tool_call
            name, args = call["name"], call["args"]
            if name == "read_file" and args.get("file_path") not in READS:
                raise ProtocolError("Unapproved input")
            result = handler(request)
            if isinstance(result, ToolMessage) and result.status != "success":
                raise ProtocolError("Tool did not execute")
            event = dict(event="tool", name=name, id=call["id"])
            if name == "read_file":
                path = args["file_path"]
                if not result.text or (path == SKILL and "Code direction: LTR" not in result.text):
                    raise ProtocolError("Missing Skill or input")
                if path == SKILL:
                    threshold = re.search(r"Code minimum pt: (\d+)", result.text)
                    if not threshold:
                        raise ProtocolError("Missing Skill typography rule")
                    self.code_minimum = int(threshold.group(1))
                    event["code_minimum_pt"] = self.code_minimum
                event["path"] = path
                self.reads.add(path)
            elif name == "write_todos":
                if self.reads == set(READS) and any(
                        t["status"] == "in_progress" for t in args["todos"]):
                    self.planned = True
                event["statuses"] = [t["status"] for t in args["todos"]]
            self.events.append(event)
            return result

        return skill_agent(self.model, workspace, [save_outline, build_deck],
                           "Read the brief, sources, courses, examples and four-levels-he-deck "
                           "Skill. Plan, save the outline, then build the deck. Use tool feedback.",
                           read_only=True, middleware=[observe])

    def _verdict(self, state):
        receipts = {(m.tool_call_id, m.name) for m in state["messages"]
                    if isinstance(m, ToolMessage) and m.status == "success"}
        recorded = [(e["id"], e["name"]) for e in self.events if e["event"] == "tool"]
        if (not self.history or not self.planned or self.reads != set(READS)
                or self.pending or receipts != set(recorded) or len(receipts) != len(recorded)):
            raise ProtocolError("Incomplete execution evidence")
        last = self.history[-1]
        if not last["passed"]:
            return "exhausted" if len(self.history) == MAX_CORRECTIONS+1 else "unresolved"
        if (sum(name == "build_deck" for _, name in recorded) !=
                sum(bool(r["path"]) for r in self.history)
                or not state.get("todos") or any(t["status"] != "completed" for t in state["todos"])):
            raise ProtocolError("Missing build receipt or incomplete plan")
        folder = self.outputs / str(last["attempt"])
        raw = (folder / "outline.json").read_bytes()
        if sha256(raw).hexdigest() != last["spec_sha256"]:
            raise ProtocolError("Final specification changed")
        checks = inspect_deck(raw, folder / "presentation.pptx")
        if checks.errors:
            raise ProtocolError("Independent inspection failed")
        frames = [shape.text_frame for slide in Presentation(folder / "presentation.pptx").slides
                  for shape in slide.shapes if shape.name == "code"]
        runs = [run for frame in frames for p in frame.paragraphs for run in p.runs if run.text]
        if len(frames) < 4 or not runs or self.code_minimum is None:
            raise ProtocolError("Missing code evidence")
        if any(r.font.size.pt < self.code_minimum for r in runs):
            raise ProtocolError("Code below the Skill minimum")
        self.events.append(dict(event="reopen", passed=True, slides=checks.slide_count,
                                code_blocks=len(frames),
                                code_rtl_flags=sorted({p._p.pPr.get("rtl") for frame in frames
                                                       for p in frame.paragraphs if p.text}),
                                fonts=sorted({r.font.name for r in runs}),
                                minimum_pt=min(r.font.size.pt for r in runs)))
        return "passed"

    def execute(self):
        if self.started:
            raise ProtocolError("Create a fresh run")
        self.started = True
        try:
            with TemporaryDirectory() as temp, tracing_context(enabled=False):
                agent = self.initialize(Path(temp))
                state = agent.invoke({"messages": [{"role": "user",
                    "content": "Generate the Hebrew academic presentation from the staged brief."}]},
                    config={"recursion_limit": 120})
                status = self._verdict(state)
        except RequestLimit:
            status = "request_limit"
        except ProtocolError as exc:
            self.events.append(dict(event="protocol_error", reason=str(exc)))
            status = "rejected"
        self.events.append(dict(event="verdict", status=status))
        with (self.reports / "trace.jsonl").open("x", encoding="utf-8") as trace:
            for event in self.events:
                print(json.dumps(event, ensure_ascii=False), file=trace)
        summary = dict(run_id=self.run_id, mode="scripted", scenario=self.model.scenario,
                       status=status, requests=sum(e["event"] == "request" for e in self.events),
                       corrections=max(0, len(self.history)-1), attempts=self.history,
                       remaining=self.history[-1]["errors"] if self.history else [],
                       path=self.history[-1]["path"] if status == "passed" else None)
        write_json(self.reports / "summary.json", summary)
        return summary
