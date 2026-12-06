import json

from app.schema import DesignSpec, to_strict_schema


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def test_strict_schema_has_no_unsupported_keywords_and_closes_every_object():
    schema = to_strict_schema(DesignSpec)
    for node in _walk(schema):
        for banned in ("oneOf", "const", "default", "discriminator"):
            assert banned not in node
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])


def test_strict_schema_keeps_property_named_title():
    schema = to_strict_schema(DesignSpec)
    assert "title" in schema["$defs"]["EventHeroProps"]["properties"]
    assert "title" in schema["$defs"]["EventHeroProps"]["required"]
    json.dumps(schema)
