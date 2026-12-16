"""Deterministic validation: schema (V-1), outcome derivation (P-8), evidence existence (V-2).

Checks that need reading (V-3 evidence fit, V-13 abstention) are model checks, added in step 4.
"""
import json
from pathlib import Path

import jsonschema

from . import outcome


def schema_errors(record: dict, schema: dict) -> list[str]:
    v = jsonschema.Draft202012Validator(schema)
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in sorted(v.iter_errors(record), key=lambda e: list(map(str, e.absolute_path)))]


def validate_record(record: dict, schema: dict) -> dict:
    return {
        "V-1": schema_errors(record, schema),
        "P-8": outcome.check(record),
    }


def load_json(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
