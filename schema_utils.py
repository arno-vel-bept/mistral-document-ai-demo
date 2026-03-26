"""Utilities for converting Pydantic models into the JSON schema format
expected by the Mistral Document AI `document_annotation_format` field.

The Mistral API requires a flat JSON schema (no `$ref` / `$defs`), and every
object node must carry `"additionalProperties": false` for strict mode.
Pydantic's `model_json_schema()` produces `$defs`/`$ref`-based schemas for
nested models, so we inline them here before sending.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


def resolve_refs(schema: dict[str, Any], defs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Recursively inline all `$ref` entries in *schema*.

    Pydantic places shared sub-schemas under a top-level ``$defs`` key and
    references them with ``{"$ref": "#/$defs/ModelName"}``.  This function
    replaces every such reference with the corresponding definition body so
    the result contains no ``$ref`` or ``$defs`` entries.

    Args:
        schema: A JSON schema dict (possibly containing ``$defs`` / ``$ref``).
        defs:   Accumulated definitions — callers should omit this; it is
                populated from the top-level ``$defs`` on the first call.

    Returns:
        A new dict with all references inlined.
    """
    if defs is None:
        defs = schema.get("$defs", {})

    # A bare {"$ref": "..."} node — replace with the resolved definition.
    if "$ref" in schema:
        ref_path = schema["$ref"]  # e.g. "#/$defs/TaskData"
        ref_name = ref_path.split("/")[-1]
        resolved_def = defs.get(ref_name, {})
        # Recursively resolve the definition itself (handles transitive refs).
        return resolve_refs(resolved_def, defs)

    result: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "$defs":
            # Drop the definitions block from the output.
            continue
        elif isinstance(value, dict):
            result[key] = resolve_refs(value, defs)
        elif isinstance(value, list):
            result[key] = [
                resolve_refs(item, defs) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            result[key] = value

    return result


def add_additional_properties_false(schema: dict[str, Any]) -> dict[str, Any]:
    """Recursively add ``"additionalProperties": false`` to every object node.

    The Mistral API's strict mode requires this on every object in the schema.
    Existing ``additionalProperties`` values are **not** overwritten.

    Args:
        schema: A (possibly nested) JSON schema dict.

    Returns:
        A new dict with ``additionalProperties: false`` on all object nodes.
    """
    result = dict(schema)

    if result.get("type") == "object":
        if "additionalProperties" not in result:
            result["additionalProperties"] = False

        if "properties" in result:
            result["properties"] = {
                k: add_additional_properties_false(v) if isinstance(v, dict) else v
                for k, v in result["properties"].items()
            }

    if "items" in result:
        items = result["items"]
        if isinstance(items, dict):
            result["items"] = add_additional_properties_false(items)

    return result


def build_document_annotation_format(model: type[BaseModel]) -> dict[str, Any]:
    """Build the ``document_annotation_format`` payload for the Mistral API.

    Converts a Pydantic model class into the JSON schema envelope that the
    Mistral Document AI endpoint expects.  The process is:

    1. Generate the raw JSON schema via Pydantic's ``model_json_schema()``.
    2. Inline all ``$ref`` / ``$defs`` entries with :func:`resolve_refs`.
    3. Add ``additionalProperties: false`` recursively with
       :func:`add_additional_properties_false`.
    4. Wrap in the ``{"type": "json_schema", "json_schema": {...}}`` envelope.

    Args:
        model: A Pydantic ``BaseModel`` subclass to use as the extraction schema.

    Returns:
        A dict ready to pass as ``document_annotation_format`` in the API payload.
    """
    raw_schema = model.model_json_schema()
    flat_schema = resolve_refs(raw_schema)
    final_schema = add_additional_properties_false(flat_schema)

    return {
        "type": "json_schema",
        "json_schema": {
            "schema": final_schema,
            "name": "document_annotation",
            "strict": True,
        },
    }
