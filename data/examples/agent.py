from langchain.agents import create_agent
from deckgen.course import CourseModel, question, answer
from deckgen.course import prerequisites, audit


def run(course_id):
    agent = create_agent(CourseModel(), tools=[prerequisites],
                         middleware=[audit([])])
    state = agent.invoke({"messages": [question(course_id)]})
    return answer(state["messages"][-1].text)
