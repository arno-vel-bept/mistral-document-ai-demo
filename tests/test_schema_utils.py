"""Tests for schema_utils — written first (TDD red phase)."""

import pytest
from pydantic import BaseModel, Field

from schema_utils import (
    add_additional_properties_false,
    build_document_annotation_format,
    resolve_refs,
)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


class SimpleModel(BaseModel):
    name: str = Field(..., description="A name.")
    count: int = Field(default=0, description="A count.")


class Inner(BaseModel):
    value: float = Field(..., description="A value.")


class Outer(BaseModel):
    label: str = Field(..., description="A label.")
    inner: Inner = Field(..., description="Nested model.")
    items: list[Inner] = Field(default_factory=list, description="List of inners.")


# ---------------------------------------------------------------------------
# resolve_refs
# ---------------------------------------------------------------------------


def test_no_refs_passthrough():
    """Schema without $ref or $defs is returned as-is (structurally)."""
    schema = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "count": {"type": "integer"},
        },
        "required": ["name"],
    }
    result = resolve_refs(schema)
    assert result["type"] == "object"
    assert result["properties"]["name"] == {"type": "string"}
    assert "$defs" not in result


def test_simple_ref_inlined():
    """A $ref pointing to a $defs entry is replaced with that entry's body."""
    schema = {
        "$defs": {
            "Inner": {
                "type": "object",
                "properties": {"value": {"type": "number"}},
                "required": ["value"],
            }
        },
        "type": "object",
        "properties": {
            "inner": {"$ref": "#/$defs/Inner"},
        },
        "required": ["inner"],
    }
    result = resolve_refs(schema)
    # $defs should be stripped from root
    assert "$defs" not in result
    # The $ref should be replaced with the definition
    inlined = result["properties"]["inner"]
    assert inlined["type"] == "object"
    assert "value" in inlined["properties"]


def test_nested_model_refs_inlined():
    """JobPosting-style model: $ref inside array items is fully inlined."""
    from mistral_schema import JobPosting

    raw = JobPosting.model_json_schema()
    result = resolve_refs(raw)

    # No $ref should remain anywhere
    import json

    serialised = json.dumps(result)
    assert "$ref" not in serialised
    assert "$defs" not in serialised

    # The tasks array items should be an inlined object
    tasks_items = result["properties"]["tasks"]["items"]
    assert tasks_items["type"] == "object"
    assert "name" in tasks_items["properties"]
    assert "time_allocation" in tasks_items["properties"]


def test_ref_resolves_transitively():
    """A $ref that itself contains another $ref is fully inlined."""
    schema = {
        "$defs": {
            "A": {"type": "string"},
            "B": {"$ref": "#/$defs/A"},
        },
        "properties": {
            "x": {"$ref": "#/$defs/B"},
        },
    }
    result = resolve_refs(schema)
    assert result["properties"]["x"] == {"type": "string"}


# ---------------------------------------------------------------------------
# add_additional_properties_false
# ---------------------------------------------------------------------------


def test_additional_properties_added_to_object():
    """A plain object schema gets additionalProperties: false."""
    schema = {
        "type": "object",
        "properties": {"x": {"type": "string"}},
    }
    result = add_additional_properties_false(schema)
    assert result["additionalProperties"] is False


def test_additional_properties_not_overwritten():
    """Existing additionalProperties value is not overwritten."""
    schema = {
        "type": "object",
        "properties": {},
        "additionalProperties": True,
    }
    result = add_additional_properties_false(schema)
    assert result["additionalProperties"] is True


def test_additional_properties_recursive():
    """Nested object properties also get additionalProperties: false."""
    schema = {
        "type": "object",
        "properties": {
            "outer_str": {"type": "string"},
            "nested": {
                "type": "object",
                "properties": {"inner_str": {"type": "string"}},
            },
        },
    }
    result = add_additional_properties_false(schema)
    assert result["additionalProperties"] is False
    assert result["properties"]["nested"]["additionalProperties"] is False


def test_additional_properties_array_items():
    """Object schemas inside array items also get additionalProperties: false."""
    schema = {
        "type": "object",
        "properties": {
            "tasks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}},
                },
            }
        },
    }
    result = add_additional_properties_false(schema)
    assert result["properties"]["tasks"]["items"]["additionalProperties"] is False


def test_non_object_nodes_unchanged():
    """String/integer/array schemas are not modified."""
    schema = {"type": "string"}
    result = add_additional_properties_false(schema)
    assert result == {"type": "string"}
    assert "additionalProperties" not in result


# ---------------------------------------------------------------------------
# build_document_annotation_format
# ---------------------------------------------------------------------------


def test_build_format_envelope_structure():
    """Output always has the correct two-level envelope."""
    result = build_document_annotation_format(SimpleModel)
    assert result["type"] == "json_schema"
    inner = result["json_schema"]
    assert inner["name"] == "document_annotation"
    assert inner["strict"] is True
    assert "schema" in inner


def test_build_format_simple_model():
    """SimpleModel produces a flat schema with additionalProperties: false."""
    result = build_document_annotation_format(SimpleModel)
    schema = result["json_schema"]["schema"]
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert "name" in schema["properties"]
    assert "count" in schema["properties"]
    assert "$ref" not in str(schema)
    assert "$defs" not in str(schema)


def test_build_format_nested_model():
    """Nested model (Outer→Inner) produces fully inlined schema with no $ref."""
    import json

    result = build_document_annotation_format(Outer)
    schema = result["json_schema"]["schema"]
    serialised = json.dumps(schema)

    assert "$ref" not in serialised
    assert "$defs" not in serialised

    # Nested object properties get additionalProperties: false
    inner_schema = schema["properties"]["inner"]
    assert inner_schema.get("additionalProperties") is False

    # Array items also get it
    items_schema = schema["properties"]["items"]["items"]
    assert items_schema.get("additionalProperties") is False


def test_build_format_job_posting():
    """Real-world JobPosting model from mistral_schema produces correct format."""
    import json

    from mistral_schema import JobPosting

    result = build_document_annotation_format(JobPosting)
    schema = result["json_schema"]["schema"]
    serialised = json.dumps(schema)

    assert "$ref" not in serialised
    assert "$defs" not in serialised
    assert schema["additionalProperties"] is False

    task_items = schema["properties"]["tasks"]["items"]
    assert task_items["type"] == "object"
    assert task_items["additionalProperties"] is False
