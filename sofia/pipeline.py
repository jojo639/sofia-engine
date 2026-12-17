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


def _batches(captures: dict, limit: int):
    batch, size = {}, 0
    for k, v in captures.items():
        if batch and size + len(v) > limit:
            yield batch
            batch, size = {}, 0
        batch[k] = v
        size += len(v)
    if batch:
        yield batch


def normalize(engine, declaration: dict, captures: dict, schema: dict, model="haiku", batch_chars=60000):
    """J1, one call per batch of captures (a large pack does not fit one call).
    Assertion and element IDs are prefixed with the batch number so they stay unique.
    Returns (sources, assertions, elements, log)."""
    sources, kept_all, elements, dropped_all, errs_all = [], [], [], [], []
    for i, batch in enumerate(_batches(captures, batch_chars), 1):
        run_input = {"run_declaration": declaration, "source_pack": batch,
                     "output_contract": "JSON object with keys sources (array of #/$defs/Source, one per capture), "
                                        "assertions (array of #/$defs/Assertion), elements (array of #/$defs/Element)"}

        def check(obj, batch=batch):
            if not isinstance(obj, dict) or not {"sources", "assertions", "elements"} <= obj.keys():
                return ["output must be an object with sources, assertions, elements"]
            _, _, errs = checks.check_assertions(obj["assertions"], batch, declaration["cutoff_date"], schema)
            return errs

        obj, errs = engine.call("J1", model, run_input, check, label=f"normalize batch {i}")
        if obj is None:
            raise RuntimeError(f"J1 batch {i} failed: " + "; ".join(errs[:5]))
        ren = {}
        for a in obj["assertions"]:
            ren[a.get("id")] = a["id"] = f"B{i}-{a.get('id')}"
        for e in obj["elements"]:
            e["id"] = f"B{i}-{e.get('id')}"
            e["support"] = [ren.get(x, x) for x in e.get("support", [])]
        kept, dropped, _ = checks.check_assertions(obj["assertions"], batch, declaration["cutoff_date"], schema)
        sources += obj["sources"]; kept_all += kept; elements += obj["elements"]
        dropped_all += dropped; errs_all += errs
    return sources, kept_all, elements, {"dropped_assertions": dropped_all, "unresolved_errors": errs_all}


def _extra_validator(schema, name):
    kp = schema["properties"]["contradictions"]["items"]["properties"][name]
    return checks.jsonschema.Draft202012Validator({"$defs": schema["$defs"], **kp})


COMPARABLE = {"c02_scope", "c06_aspect_a", "c07_aspect_b", "c09_basis_of_opposition", "c10_object_of_opposition",
              "c16_antagonism", "c17_leading_aspect", "c18_opposing_aspect", "c20_stage"}


def _component_check(schema, keys, extra=None):
    validators = {k: checks.sediment_validator(schema, k) for k in keys}
    xv = {"candidates": _extra_validator(schema, "linked_candidates"),
          "system_position": _extra_validator(schema, "system_position")}

    def check(obj):
        if not isinstance(obj, dict) or "components" not in obj:
            return ["output must be an object with 'components'"]
        errs = []
        for k in keys:
            if k not in obj["components"]:
                errs.append(f"missing {k}")
            else:
                c = obj["components"][k]
                errs += checks.errors_for(validators[k], c, k)
                if k in COMPARABLE and isinstance(c, dict) and c.get("status") == "filled" and not c.get("answer"):
                    errs.append(f"{k}: comparable-core component needs `answer` and `answer_reason` (protocol 3.5)")
        if extra and extra in obj:
            errs += checks.errors_for(xv[extra], obj[extra], extra)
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
                                        "may be empty), notes (string). Every comparable-core component (2, 6, 7, 9, 10, 16, 17, 18, "
                                        "20) carries `answer` (the Ontology Spec code or vocabulary term, protocol 3.5) and "
                                        "`answer_reason` (one line)"
                                        + (", gate1 (object: passed bool, rejection_code or null), candidates (array, each per the schema's "
                                           "contradictions.items.properties.linked_candidates items)"
                                           if job == "J2.1" else "")
                                        + (", lens_readings (array of #/$defs/LensReading), category_summaries (object), "
                                           "system_position (object per the schema's contradictions.items.properties.system_position: rule, "
                                           "c24_principal_contradiction with answer = rank number or 'principal so far', c25 to c27 if they apply), "
                                           "judgment_tests (array of {id, result, notes}; id exactly V-5, V-7, V-8 or V-16)"
                                           if job == "J2.4" else "")}
        obj, errs = engine.call(job, model, run_input, _component_check(schema, keys, {"J2.1": "candidates", "J2.4": "system_position"}.get(job)),
                               label=f"reader {reader}")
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
                     "system_position": last.get("system_position", {}),
                     "lens_readings": last.get("lens_readings", []), "contested_components": [],
                     "linked_candidates": reading["steps"].get("J2.1", {}).get("candidates", [])}
    rd = dict(declaration)
    if isinstance(rd.get("subject"), dict):
        rd["subject"] = rd["subject"].get("title", "")
    record = {"id": record_id, "version": version, "previous_version": None, "protocol_version": "0.6",
              "run_declaration": rd, "process_log": [], "subject": declaration.get("subject", {}),
              "sources": sources, "assertions": assertions, "elements": elements,
              "contradictions": [contradiction], "category_summaries": last.get("category_summaries", {}),
              "validation": {"tests": [dict(t, id=t["id"].split("(")[0].strip()) if isinstance(t, dict) and "id" in t else t
                                        for t in last.get("judgment_tests", [])]}, "provenance": {}}
    gate1 = reading["log"].get("gate1", {}).get("passed", True)
    contradiction["outcome"] = outcome.derive(contradiction, gate1)
    return record
