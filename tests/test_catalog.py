import pytest
from pydantic import ValidationError

from deckgen.catalog import Catalog, load_catalog
from deckgen.schema import load_inputs, validate_inputs


def test_direct_prerequisites():
    catalog = load_catalog()
    assert catalog.lookup("CS201") == ["CS101", "MA101"]
    assert catalog.lookup("CS301") == ["CS201"]
    assert catalog.lookup("CS101") == []
    with pytest.raises(KeyError):
        catalog.lookup("CS999")


@pytest.mark.parametrize("field,value", [
    ("id", "MA101"), ("name", "English"), ("credits", "4"),
    ("prerequisites", ["CS999"]), ("prerequisites", ["CS301"]),
    ("prerequisites", ["MA101", "MA101"]),
])
def test_invalid_catalog(field, value):
    data = load_catalog().model_dump()
    data["courses"][0][field] = value
    with pytest.raises(ValidationError):
        Catalog.model_validate(data)


def test_input_consistency():
    brief, registry, catalog = load_inputs()
    assert brief.slide_count == 22
    assert set(brief.allowed_source_ids) == {s.id for s in registry.sources}
    brief.course_id = "CS101"
    with pytest.raises(ValueError, match="Question"):
        validate_inputs(brief, registry, catalog)
    brief.allowed_source_ids.append("unknown")
    with pytest.raises(ValueError, match="source"):
        validate_inputs(brief, registry, catalog)
