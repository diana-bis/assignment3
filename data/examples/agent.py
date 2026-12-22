from deckgen.catalog import load_catalog


def run(course_id):
    lookup = load_catalog().lookup
    tools = {"prerequisites": lookup}
    request = {"name": "prerequisites", "argument": course_id}
    result = tools[request["name"]](request["argument"])
    return result
