from deckgen.catalog import load_catalog


def run(course_id):
    lookup = load_catalog().lookup
    result = lookup(course_id)
    return result
