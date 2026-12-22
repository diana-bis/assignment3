"""Check the notebook's Mermaid render against the live compiled graph."""
from hashlib import sha256
from xml.etree import ElementTree

from deckgen.catalog import ROOT
from deckgen.course import course_graph


def test_render_matches_compiled_graph():
    graph = course_graph().get_graph()
    source = (graph.draw_mermaid().replace("<p>__start__</p>", "START")
                                 .replace("<p>__end__</p>", "END")
                                 .replace("fill-opacity:0", "fill:#d5f5ef"))
    svg = (ROOT / "data/course-graph.svg").read_text(encoding="utf-8")
    assert svg.startswith(f"<!-- {sha256(source.encode()).hexdigest()} -->")
    diagram = ElementTree.fromstring(svg)
    labels = {node.text for node in diagram.findall(".//{*}text") if node.text}
    expected = {"__start__": "START", "__end__": "END"}
    assert labels == {expected.get(name, name) for name in graph.nodes}
    links = {node.get("id"): "edge-pattern-dotted" in node.get("class", "")
             for node in diagram.iter() if node.get("data-edge") == "true"}
    assert links == {f"L_{e.source}_{e.target}_0": e.conditional for e in graph.edges}
