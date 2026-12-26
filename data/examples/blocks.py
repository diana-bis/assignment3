from langchain_core.tools import tool
from deckgen.course import CourseModel, question, answer, search

@tool
def prerequisites(course_id: str) -> str:
    """Find direct prerequisites in the course catalog."""
    return search(course_id)

def run(course_id):
    model = CourseModel().bind_tools([prerequisites])
    ask = question(course_id)  # HumanMessage
    ai = model.invoke([ask])  # AIMessage
    found = prerequisites.invoke(ai.tool_calls[0])  # ToolMessage
    return answer(model.invoke([ask, ai, found]).text)
