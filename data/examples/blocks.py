from deckgen.course import CourseModel, question, answer
from deckgen.course import prerequisites


def run(course_id):
    model = CourseModel().bind_tools([prerequisites])
    prompt = question(course_id)
    proposal = model.invoke([prompt])
    result = prerequisites.invoke(proposal.tool_calls[0])
    final = model.invoke([prompt, proposal, result])
    return answer(final.text)
