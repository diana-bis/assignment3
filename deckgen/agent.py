"""Single-agent factory shared by the course demo and future deck workflow."""
from contextlib import contextmanager
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from deepagents import (FilesystemMiddleware, FilesystemPermission,
                        GeneralPurposeSubagentProfile, HarnessProfile,
                        create_deep_agent, register_harness_profile)
from deepagents.backends import FilesystemBackend
from langchain.agents.middleware import TodoListMiddleware

from .catalog import ROOT
from .course import CourseModel, prerequisites, question


def restrict(model):
    """Disable delegation and shell access for every agent using this model."""
    model_name = getattr(model, "model_name", None) or model.model
    register_harness_profile(model_name, HarnessProfile(
        general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
        excluded_tools=frozenset({"execute", "task"})))


def skill_agent(model, workspace, tools, prompt, *, read_only=False, middleware=()):
    """Expose only the supplied tools, task planning and limited file access."""
    restrict(model)
    backend = FilesystemBackend(root_dir=str(workspace), virtual_mode=True)
    allowed = ["read_file"] if read_only else ["read_file", "write_file"]
    files = FilesystemMiddleware(backend=backend, tools=allowed)
    return create_deep_agent(
        model=model, tools=tools, system_prompt=prompt, backend=backend,
        skills=["/skills/"], middleware=[files, TodoListMiddleware(), *middleware],
        permissions=[FilesystemPermission(operations=["write"],
                                          paths=["/**" if read_only else "/skills/**"],
                                          mode="deny")])


def course_agent(workspace):
    return skill_agent(CourseModel(deep=True), workspace, [prerequisites],
                       "Read the course-lookup Skill and follow it for this question.")


@contextmanager
def course_workspace():
    """Yield a temporary folder holding only the course-lookup Skill."""
    restrict(CourseModel())
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        copytree(ROOT / "workspace/skills/course-lookup", folder / "skills/course-lookup")
        yield folder


def deep_lookup(course_id):
    """Use a fresh workspace so notebook reruns never reuse a previous answer."""
    with course_workspace() as folder:
        agent = course_agent(folder)
        result = agent.invoke({"messages": [question(course_id)]},
                              config={"recursion_limit": 80})
        saved = (folder / "answer.json").read_text(encoding="utf-8")
        if saved.strip() != result["messages"][-1].text:
            raise ValueError("Answer file differs from the reported tool result")
        return result, saved
