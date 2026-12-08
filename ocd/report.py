"""Checking a worker's JSON report against the subset of JSON Schema the skills' schemas use.

Every report carries the envelope below on top of what its skill's schema asks for, so the
owner can tell whether the work finished and which agent session to reclaim afterwards.
Covered keywords: type, required, properties, additionalProperties: false, enum, items.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ENVELOPE: dict[str, Any] = {
    "type": "object",
    "required": ["status", "summary", "session"],
    "properties": {
        "status": {"enum": ["done", "partial", "blocked"]},
        "summary": {"type": "string"},
        "session": {"type": "string"},
    },
}

TYPES: dict[str, Any] = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "integer": int, "number": (int, float), "null": type(None),
}


def check(schema: dict[str, Any], value: Any, path: str = "") -> list[str]:
    problems: list[str] = []
    _check(schema, value, path, problems)
    return problems


def _check(schema: dict[str, Any], value: Any, path: str, problems: list[str]) -> None:
    kind = schema.get("type")
    if kind:
        kinds = kind if isinstance(kind, list) else [kind]
        ok = any(isinstance(value, TYPES[k]) and not (k in ("integer", "number") and isinstance(value, bool))
                 for k in kinds)
        if not ok:
            problems.append(f"{path or '$'}: expected {kind}, got {type(value).__name__}")
            return
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{path or '$'}: {value!r} not in {schema['enum']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                problems.append(f"{path or '$'}: missing {key}")
        for key, sub in value.items():
            if key in props:
                _check(props[key], sub, f"{path}.{key}", problems)
            elif schema.get("additionalProperties") is False:
                problems.append(f"{path or '$'}: unexpected {key}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            _check(schema["items"], item, f"{path}[{i}]", problems)


def with_envelope(schema: dict[str, Any] | None) -> dict[str, Any]:
    """The skill's schema with the envelope's fields added, so both are checked in one pass."""
    if not schema:
        return ENVELOPE
    merged = dict(schema)
    merged["properties"] = {**ENVELOPE["properties"], **schema.get("properties", {})}
    merged["required"] = sorted(set(ENVELOPE["required"]) | set(schema.get("required", [])))
    merged.setdefault("type", "object")
    return merged


def check_file(report: Path, schema_path: Path | None) -> tuple[str, list[str], dict[str, Any]]:
    """Returns (verdict, problems, report) where verdict is REPORT_OK, REPORT_MISSING or REPORT_BAD."""
    if not report.exists():
        return "REPORT_MISSING", [f"{report} does not exist"], {}
    try:
        data = json.loads(report.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        return "REPORT_BAD", [f"not valid JSON: {err}"], {}
    schema = json.loads(schema_path.read_text(encoding="utf-8")) if schema_path else None
    problems = check(with_envelope(schema), data)
    return ("REPORT_OK" if not problems else "REPORT_BAD"), problems[:20], data if isinstance(data, dict) else {}
