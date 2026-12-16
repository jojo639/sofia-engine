"""Code checks run between jobs (doc 05 'Code after ...')."""
from datetime import date

import jsonschema


def _sub(schema: dict, ref: str) -> jsonschema.Draft202012Validator:
    return jsonschema.Draft202012Validator({"$defs": schema["$defs"], "$ref": ref})


def sediment_validator(schema: dict, key: str) -> jsonschema.Draft202012Validator:
    prop = schema["properties"]["contradictions"]["items"]["properties"]["sediment"]["properties"][key]
    return jsonschema.Draft202012Validator({"$defs": schema["$defs"], **prop})


def errors_for(validator, obj, where: str) -> list[str]:
    return [f"{where}/{'/'.join(map(str, e.absolute_path))}: {e.message}" for e in validator.iter_errors(obj)]


def passage_in_capture(passage: str, capture_text: str) -> bool:
    """V-2: the passage must be an exact substring of its capture (whitespace-normalised)."""
    norm = lambda t: " ".join(t.split())
    return norm(passage) in norm(capture_text)


def check_assertions(assertions: list, captures: dict, cutoff: str, schema: dict) -> tuple[list, list, list[str]]:
    """Return (kept, dropped, schema_errors). Drops: passage not in capture, unknown source, after cutoff."""
    v = _sub(schema, "#/$defs/Assertion")
    kept, dropped, errs, seen = [], [], [], set()
    cut = date.fromisoformat(cutoff[:10])
    for a in assertions:
        errs += errors_for(v, a, f"assertions/{a.get('id', '?')}")
        src = captures.get(a.get("source_id"))
        why = None
        if src is None:
            why = "unknown source_id"
        elif not passage_in_capture(a.get("passage", ""), src):
            why = "passage not found in capture (V-2)"
        else:
            d = str(a.get("claim_date", ""))[:10]
            try:
                if d and date.fromisoformat(d) > cut:
                    why = "dated after cutoff"
            except ValueError:
                pass
        key = (a.get("source_id"), " ".join(a.get("passage", "").split()), a.get("claim_date"))
        if why is None and key in seen:
            why = "duplicate passage"
        if why:
            dropped.append({"id": a.get("id"), "reason": why})
        else:
            seen.add(key)
            kept.append(a)
    return kept, dropped, errs


def cited_ids(component: dict) -> set:
    return set(component.get("support", []) or [])


def unsupported_citations(sediment: dict, pool_ids: set) -> list[str]:
    return [f"{k}: cites {sorted(cited_ids(c) - pool_ids)} not in the assertion pool"
            for k, c in sediment.items() if isinstance(c, dict) and cited_ids(c) - pool_ids]
