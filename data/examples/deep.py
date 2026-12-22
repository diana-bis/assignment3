from deckgen.agent import deep_lookup
from deckgen.course import answer


def run(course_id):
    state, saved = deep_lookup(course_id)
    return answer(saved)
