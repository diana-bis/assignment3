"""Exercise the installed frameworks. No provider, model key or network needed."""
import json
import socket
from shutil import copytree

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.graph.state import CompiledStateGraph
from langsmith import tracing_context

from data.examples import blocks, graph, agent, deep
from deckgen.agent import course_agent, deep_lookup
from deckgen.catalog import ROOT, Catalog, load_catalog
from deckgen.course import CourseModel, audit, course_graph, prerequisites, question


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("Unexpected network connection")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with tracing_context(enabled=False):
        yield


@pytest.mark.parametrize("module", [blocks, graph, agent, deep])
def test_framework_results(module):
    for key in ("CS201", "CS101", "CS301"):
        assert module.run(key) == load_catalog().lookup(key)
    with pytest.raises(KeyError, match="CS999"):
        module.run("CS999")


def test_proposal_and_execution_are_distinct(monkeypatch):
    calls = []
    original = Catalog.lookup

    def spy(self, key):
        calls.append(key)
        return original(self, key)

    monkeypatch.setattr(Catalog, "lookup", spy)
    assert isinstance(prerequisites, BaseTool)
    message = question("CS201")
    assert isinstance(message, HumanMessage)
    model = CourseModel().bind_tools([prerequisites])
    proposal = model.invoke([message])
    assert isinstance(proposal, AIMessage)
    assert not calls
    tool_result = prerequisites.invoke(proposal.tool_calls[0])
    assert isinstance(tool_result, ToolMessage)
    assert tool_result.tool_call_id == proposal.tool_calls[0]["id"]
    assert calls == ["CS201"]
    assert model.invoke([message, proposal, tool_result]).text == tool_result.text


@pytest.mark.parametrize("key,route", [("CS201", "found"), ("CS999", "unknown")])
def test_graph_events(key, route):
    compiled = course_graph()
    assert isinstance(compiled, CompiledStateGraph)
    updates = list(compiled.stream({"course_id": key}, stream_mode="updates"))
    assert [next(iter(step)) for step in updates] == ["lookup", route]
    assert compiled.invoke({"course_id": key})["status"] == route


def test_middleware_around_real_agent_tool():
    events = []
    compiled = create_agent(CourseModel(), tools=[prerequisites], middleware=[audit(events)])
    assert isinstance(compiled, CompiledStateGraph)
    result = compiled.invoke({"messages": [question("CS201")]})
    assert [m.type for m in result["messages"]] == ["human", "ai", "tool", "ai"]
    assert events == [("prerequisites", "success")]


def test_skill_and_saved_answer():
    result, saved = deep_lookup("CS201")
    messages = result["messages"]
    calls = [m.tool_calls[0] for m in messages if isinstance(m, AIMessage) and m.tool_calls]
    tools = [m for m in messages if isinstance(m, ToolMessage)]
    assert [m.name for m in tools] == [
        "read_file", "write_todos", "prerequisites", "write_file", "write_todos"]
    assert all(m.status == "success" for m in tools)
    assert [m.tool_call_id for m in tools] == [call["id"] for call in calls]
    assert calls[0]["args"]["file_path"] == "/skills/course-lookup/SKILL.md"
    assert "Lookup tool: prerequisites" in tools[0].text
    assert calls[1]["args"]["todos"][0]["status"] == "in_progress"
    assert result["todos"][0]["status"] == "completed"
    assert json.loads(saved) == json.loads(tools[2].text)
    assert json.loads(saved)["prerequisites"] == ["CS101", "MA101"]


def test_skill_rule_actually_controls_tool_selection(tmp_path):
    folder = tmp_path / "skills/course-lookup"
    copytree(ROOT / "workspace/skills/course-lookup", folder)
    skill = folder / "SKILL.md"
    skill.write_text(skill.read_text().replace("Lookup tool: prerequisites",
                                               "Lookup tool: unavailable"))
    compiled = course_agent(tmp_path)
    with pytest.raises(ValueError, match="Unregistered tool: unavailable"):
        compiled.invoke({"messages": [question("CS201")]})
    assert not (tmp_path / "answer.json").exists()
