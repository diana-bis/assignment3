"""Deterministic LangChain model for integration testing only."""
import json
import re
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from .catalog import Catalog
from .schema import Brief, Registry
from .scripted_outline import compose
from .workflow import MAX_REQUESTS

SKILL = "/skills/four-levels-he-deck/SKILL.md"
INPUTS = ("brief.json", "sources.json", "courses.json", "examples.json")
READS = (SKILL, *("/inputs/" + name for name in INPUTS))
ALLOWED = {"read_file", "write_todos", "save_outline", "build_deck"}
SECTION_TOOLS = (ALLOWED - {"save_outline"}) | {"submit_section", "repair_sections"}


class RequestLimit(RuntimeError):
    pass


def file_body(text):
    """Remove the line-number prefix supplied by read_file."""
    text = re.sub(r"^@@ lines [^\n]+@@\n", "", text)
    return re.sub(r"(?m)^[ \t]*\d+[ \t]+", "", text).strip()


class DeckScript(BaseChatModel):
    model_name: str = "assignment3:scripted-deck"
    scenario: Literal["clean", "repair", "persistent"] = "clean"
    budget: int = MAX_REQUESTS
    events: list[dict]
    bound: tuple[str, ...] = ()

    @property
    def _llm_type(self):
        return "offline-presentation"

    def bind_tools(self, tools, **kwargs):
        names = tuple(t.name if hasattr(t, "name") else t["name"] for t in tools)
        if set(names) != self.allowed_tools():
            raise RuntimeError(f"Unexpected tool set: {names}")
        return self.model_copy(update={"bound": names})

    def allowed_tools(self):
        return ALLOWED

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        number = 1 + sum(e["event"] == "request" for e in self.events)
        if number > min(MAX_REQUESTS, self.budget):
            raise RequestLimit("Request limit reached")
        self.events.append({"event": "request", "number": number})
        calls = self.decide(messages)
        response = AIMessage(content="" if calls else "Offline workflow ended.",
                             tool_calls=[dict(name=name, args=args, id=f"r{number}-{i}")
                                         for i, (name, args) in enumerate(calls)])
        return ChatResult(generations=[ChatGeneration(message=response)])

    def decide(self, messages):
        results = [m for m in messages if isinstance(m, ToolMessage)]
        if not results:
            prompt = next(m.text for m in messages if isinstance(m, SystemMessage))
            if SKILL not in prompt:
                raise RuntimeError("Undiscovered Skill")
            return [("read_file", {"file_path": path}) for path in READS]
        if any(m.status == "error" for m in results):
            return []
        if results[-1].name == "read_file":
            return [("write_todos", {"todos": [
                {"content": "Draft the four levels from the brief", "status": "in_progress"},
                {"content": "Build and inspect the saved deck", "status": "pending"}]})]
        last = results[-1]
        if last.name == "write_todos" and len(results) > len(READS)+1:
            return []
        feedback = json.loads(last.text) if last.name in {"save_outline", "build_deck"} else {}
        if feedback.get("passed"):
            if last.name == "save_outline":
                return [("build_deck", {"spec_path": feedback["spec_path"],
                                        "output_name": "presentation.pptx"})]
            return [("write_todos", {"todos": [
                {"content": "Draft the four levels from the brief", "status": "completed"},
                {"content": "Build and inspect the saved deck", "status": "completed"}]})]
        if feedback and not feedback["retry"]:
            return []
        if feedback:
            # Repair only a diagnosed catalog error, leaving all other fields intact.
            if not any("catalog mismatch" in e["detail"] for e in feedback["errors"]):
                return []
            prior = next(call for m in reversed(messages)
                         for call in getattr(m, "tool_calls", []) if call["name"] == "save_outline")
            draft = json.loads(prior["args"]["outline_json"])
            if self.scenario != "persistent":
                catalog = Catalog.model_validate_json(file_body(results[3].text))
                for slide in draft["slides"]:
                    if slide["type"] == "code" and any(
                            e["detail"].startswith(slide["id"] + ":") for e in feedback["errors"]):
                        slide["expected_output"] = catalog.lookup(slide["input"])
        else:
            skill, brief, sources, catalog, examples = (file_body(m.text) for m in results[:5])
            if "Code direction: LTR" not in skill or "Code font: Consolas" not in skill:
                raise RuntimeError("Missing presentation style rules")
            draft = compose(Brief.model_validate_json(brief), Registry.model_validate_json(sources),
                            Catalog.model_validate_json(catalog), json.loads(examples))
            if self.scenario != "clean":
                next(s for s in draft["slides"] if s["type"] == "code")["expected_output"] = []
        return [("save_outline", {"outline_json": json.dumps(draft, ensure_ascii=False)})]


class SectionScript(DeckScript):
    """Offline demonstration using the same section tools as the Gemini agent."""

    def allowed_tools(self):
        return SECTION_TOOLS

    def decide(self, messages):
        from .section_validation import SECTIONS

        results = [m for m in messages if isinstance(m, ToolMessage)]
        if not results or results[-1].name in ("read_file", "build_deck"):
            return super().decide(messages)
        if results[-1].name == "write_todos":
            name = "A"
        else:
            receipt = json.loads(results[-1].text)
            if receipt.get("spec_path"):
                return [("build_deck", dict(spec_path=receipt["spec_path"],
                                            output_name="presentation.pptx"))]
            name = receipt.get("next_section")
            if not name:
                return []
        _, brief, sources, catalog, examples = (file_body(m.text) for m in results[:5])
        slides = compose(Brief.model_validate_json(brief), Registry.model_validate_json(sources),
                         Catalog.model_validate_json(catalog), json.loads(examples))["slides"]
        ids = {s["id"]: f"s{i:02}" for i, s in enumerate(slides, 1)}
        part = [slides[i-1] for i in SECTIONS[name]]
        for s in part:
            s["id"] = ids[s["id"]]
            if "dependencies" in s:
                s["dependencies"] = [ids[d] for d in s["dependencies"]]
        return [("submit_section", dict(section=name, slides_json=json.dumps(part, ensure_ascii=False)))]
