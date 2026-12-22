from deckgen.catalog import load_catalog


def run(course_id):
    lookup = load_catalog().lookup
    state = {"course": course_id}
    state["requirements"] = lookup(state["course"])
    result = state["requirements"]
    return result
