from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from langchain.agents.middleware import TodoListMiddleware
from deckgen import course
from deckgen.agent import course_workspace

def run(course_id):
    with course_workspace() as root:
        agent = create_deep_agent(course.CourseModel(deep=True),
            [course.prerequisites], skills=["/skills/"],
            middleware=[TodoListMiddleware()],
            backend=FilesystemBackend(root, virtual_mode=True))
        agent.invoke({"messages": [course.question(course_id)]})
        return course.answer((root / "answer.json").read_text())
