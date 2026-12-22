from deckgen.catalog import load_catalog


def run(course_id):
    lookup = load_catalog().lookup
    plan = [course_id]
    guide = {key: lookup(key) for key in plan}
    result = guide[course_id]
    return result
