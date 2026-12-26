"""Offline course demonstrations. Only the model's decisions are scripted."""
import json
import re
from typing import TypedDict

from langchain.agents.middleware import wrap_tool_call
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph

from .catalog import load_catalog
from .schema import load_inputs


def question(course_id):
    brief, _, _ = load_inputs()
    return HumanMessage(content=brief.question.replace(brief.course_id, course_id))


@tool
def prerequisites(course_id: str) -> str:
    """Look up direct prerequisites in the university's local course catalog."""
    try:
        ids = load_catalog().lookup(course_id)
    except KeyError:
        ids = None
    return json.dumps({"course": course_id, "prerequisites": ids})


# The undecorated lookup, for examples that declare their own @tool.
search = prerequisites.func


def answer(text):
    """Keep unknown courses distinct from courses with zero prerequisites."""
    data = json.loads(text)
    if data["prerequisites"] is None:
        raise KeyError(data["course"])
    return data["prerequisites"]


class CourseModel(BaseChatModel):
    """Deterministic tool selector. It cannot look up or invent prerequisites."""
    model_name: str = "assignment3:course"
    deep: bool = False
    bound: tuple[str, ...] = ()

    @property
    def _llm_type(self):
        return "assignment3-script"

    def bind_tools(self, tools, **kwargs):
        names = tuple(t.name if hasattr(t, "name") else t["name"] for t in tools)
        if {"task", "execute"}.intersection(names):
            raise RuntimeError("Delegation and shell execution are disabled")
        return self.model_copy(update={"bound": names})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        message = self.respond(messages)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def respond(self, messages):
        prompt = next(m.text for m in messages if isinstance(m, HumanMessage))
        course_id = re.search(r"\b[A-Z]{2,5}\d{3}\b", prompt).group()
        results = [m for m in messages if isinstance(m, ToolMessage)]
        if any(m.status == "error" for m in results):
            raise RuntimeError("Framework reported a failed tool call")

        def request(name, **args):
            if name not in self.bound:
                raise ValueError(f"Unregistered tool: {name}")
            call = dict(name=name, args=args, id=f"call-{len(results)+1}")
            return AIMessage(content="", tool_calls=[call])

        if not self.deep:
            if not results:
                return request("prerequisites", course_id=course_id)
            return AIMessage(content=results[-1].text)

        # Require the actual discovery prompt and read the Skill before acting.
        if not results:
            system = next(m.text for m in messages if isinstance(m, SystemMessage))
            path = re.search(r"/skills/course-lookup/SKILL\.md", system)
            if not path:
                raise RuntimeError("Skill was not discovered")
            return request("read_file", file_path=path.group())
        rule = re.search(r"Lookup tool: ([a-z_]+)", results[0].text)
        if not rule:
            raise RuntimeError("Missing lookup rule in the loaded Skill")
        if len(results) in (1, 4):
            status = "in_progress" if len(results) == 1 else "completed"
            return request("write_todos", todos=[
                {"content": f"Look up and save {course_id}", "status": status}])
        if len(results) == 2:
            return request(rule.group(1), course_id=course_id)
        lookup = results[2].text
        if len(results) == 3:
            return request("write_file", file_path="/answer.json", content=lookup)
        return AIMessage(content=lookup)


class CourseState(TypedDict, total=False):
    course_id: str
    result: str
    status: str


def lookup(state: CourseState):
    result = prerequisites.invoke({"course_id": state["course_id"]})
    return {"result": result}


def route(state: CourseState):
    return "unknown" if json.loads(state["result"])["prerequisites"] is None else "found"


def course_graph():
    graph = StateGraph(CourseState)
    graph.add_node("lookup", lookup)
    graph.add_node("found", lambda state: {"status": "found"})
    graph.add_node("unknown", lambda state: {"status": "unknown"})
    graph.add_edge(START, "lookup")
    graph.add_conditional_edges("lookup", route, ["found", "unknown"])
    graph.add_edge("found", END)
    graph.add_edge("unknown", END)
    return graph.compile()


def audit(events):
    """Record completed tool executions via LangChain middleware."""
    @wrap_tool_call
    def record(request, handler):
        result = handler(request)
        events.append((request.tool_call["name"], result.status))
        return result
    return record
