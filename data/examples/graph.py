from deckgen.course import course_graph, answer


def run(course_id):
    graph = course_graph()
    state = graph.invoke({"course_id": course_id})
    return answer(state["result"])
