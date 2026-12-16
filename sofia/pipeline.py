"""Steps 3 to 5 of the plan: normalize (J1), two independent readers (J2.1 to J2.4).

A reader never sees the other reader's output (DR-22). Each J2 call sees the declaration,
the shared assertion pool, and its own reader's earlier calls.
"""
import json
from pathlib import Path

from . import checks, outcome
from .components import number
from .hashing import sha256_file

PHASE_COMPONENTS = {
    "J2.1": ["c01_process", "c02_scope", "c10_object_of_opposition", "c06_aspect_a", "c07_aspect_b",
             "c09_basis_of_opposition", "c08_aspect_characteristics"],
    "J2.2": ["c11_unity_identity", "c12_interdependence", "c13_mutual_penetration", "c14_struggle",
             "c15_transformation_into_opposites", "c16_antagonism", "c03_historical_specificity",
             "c04_particularity", "c01_process", "c02_scope"],
    "J2.3": ["c17_leading_aspect", "c18_opposing_aspect", "c19_uneven_development", "c20_stage",
             "c21_change_in_predominance", "c22_conditions_of_transformation", "c23_qualitative_transformation"],
    "J2.4": ["c28_origin", "c29_reproduction", "c30_manifestations", "c31_transformation_mechanisms",
             "c32_resolution_supersession"],
}


def load_pack(pack_dir: str | Path) -> dict:
    """A sealed source pack: SRC-*.md captures and SHA256SUMS.txt. Hashes must match."""
    pack_dir = Path(pack_dir)
    sums = {}
    sums_file = pack_dir / "SHA256SUMS.txt"
    if sums_file.exists():
        for line in sums_file.read_text().splitlines():
            if line.strip():
                digest, name = line.split(maxsplit=1)
                sums[name.strip().lstrip("*")] = digest
    captures = {}
    for f in sorted(pack_dir.glob("SRC-*.md")):
        if f.name in sums and sums[f.name] != sha256_file(f):
            raise ValueError(f"source pack hash mismatch: {f.name}")
        captures[f.stem] = f.read_text(encoding="utf-8")
    if not captures:
        raise ValueError(f"no SRC-*.md captures in {pack_dir}")
    return captures


def normalize(engine, declaration: dict, captures: dict, schema: dict, model="haiku"):
    """J1. Returns (sources, assertions, elements, log)."""
    run_input = {"run_declaration": declaration, "source_pack": captures,
                 "output_contract": "JSON object with keys sources (array of #/$defs/Source), "
                                    "assertions (array of #/$defs/Assertion), elements (array of #/$defs/Element)"}

    def check(obj):
        if not isinstance(obj, dict) or not {"sources", "assertions", "elements"} <= obj.keys():
            return ["output must be an object with sources, assertions, elements"]
        _, _, errs = checks.check_assertions(obj["assertions"], captures, declaration["cutoff_date"], schema)
        return errs

    obj, errs = engine.call("J1", model, run_input, check, label="normalize")
    if obj is None:
        raise RuntimeError("J1 failed: " + "; ".join(errs[:5]))
    kept, dropped, _ = checks.check_assertions(obj["assertions"], captures, declaration["cutoff_date"], schema)
    return obj["sources"], kept, obj["elements"], {"dropped_assertions": dropped, "unresolved_errors": errs}


def _component_check(schema, keys):
    validators = {k: checks.sediment_validator(schema, k) for k in keys}

    def check(obj):
        if not isinstance(obj, dict) or "components" not in obj:
            return ["output must be an object with 'components'"]
        errs = []
        for k in keys:
            if k not in obj["components"]:
                errs.append(f"missing {k}")
            else:
                errs += checks.errors_for(validators[k], obj["components"][k], k)
        return errs
    return check


def read(engine, reader: str, model: str, declaration: dict, pool: dict, schema: dict) -> dict:
    """J2.1 to J2.4 for one reader. Returns the reader's contradiction parts and a log."""
    own: dict = {}
    log = {"reader": reader, "model": model, "unknown_after_retry": [], "added_assertions": []}
    for job, keys in PHASE_COMPONENTS.items():
        run_input = {"run_declaration": declaration, "assertion_pool": pool, "your_earlier_steps": own,
                     "output_contract": f"JSON object: components (object with keys {keys}, each per the schema's "
                                        "sediment property of that name), added_assertions (array of #/$defs/Assertion, "
                                        "may be empty), notes (string)"
                                        + (", gate1 (object: passed bool, rejection_code or null), candidates (array)"
                                           if job == "J2.1" else "")
                                        + (", lens_readings (array of #/$defs/LensReading), category_summaries (object), "
                                           "judgment_tests (array of {id, result, notes} for V-5d, V-7, V-8, V-16)"
                                           if job == "J2.4" else "")}
        obj, errs = engine.call(job, model, run_input, _component_check(schema, keys), label=f"reader {reader}")
        obj = obj or {"components": {}}
        comps = obj.get("components", {})
        bad = {e.split("/")[0].replace("missing ", "") for e in errs}
        for k in keys:
            if k not in comps or k in bad:
                comps[k] = {"status": "unknown", "if_unknown": f"reader output failed checks after one retry ({job})"}
                log["unknown_after_retry"].append(k)
        own[job] = {**obj, "components": comps}
        log["added_assertions"] += [a.get("id") for a in obj.get("added_assertions", [])]
        if job == "J2.1" and not obj.get("gate1", {}).get("passed", True):
            log["gate1"] = obj["gate1"]
            break
    return {"steps": own, "log": log}


def assemble(record_id: str, declaration: dict, sources, assertions, elements, reading: dict, version: int = 1) -> dict:
    """Build a record from one reader's steps. Outcome is computed, never taken from the model."""
    sediment = {}
    for job in PHASE_COMPONENTS:
        sediment.update(reading["steps"].get(job, {}).get("components", {}))
    last = reading["steps"].get("J2.4", {})
    contradiction = {"id": "K1", "time_scale": declaration.get("time_scale", "conjuncture"),
                     "sediment": dict(sorted(sediment.items(), key=lambda kv: number(kv[0]))),
                     "lens_readings": last.get("lens_readings", []), "contested_components": [],
                     "linked_candidates": reading["steps"].get("J2.1", {}).get("candidates", [])}
    record = {"id": record_id, "version": version, "previous_version": None, "protocol_version": "0.6",
              "run_declaration": declaration, "process_log": [], "subject": declaration.get("subject", {}),
              "sources": sources, "assertions": assertions, "elements": elements,
              "contradictions": [contradiction], "category_summaries": last.get("category_summaries", {}),
              "validation": {"tests": last.get("judgment_tests", [])}, "provenance": {}}
    gate1 = reading["log"].get("gate1", {}).get("passed", True)
    contradiction["outcome"] = outcome.derive(contradiction, gate1)
    return record
