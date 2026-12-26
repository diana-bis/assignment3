from langgraph.graph import START, StateGraph
from deckgen.course import CourseState, lookup, route, answer

def run(course_id):
    graph = StateGraph(CourseState)
    graph.add_node("lookup", lookup)
    graph.add_node("found", lambda s: {"status": "found"})
    graph.add_node("unknown", lambda s: {"status": "unknown"})
    graph.add_edge(START, "lookup")
    graph.add_conditional_edges("lookup", route)
    state = graph.compile().invoke({"course_id": course_id})
    return answer(state["result"])
