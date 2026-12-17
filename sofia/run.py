"""One full engine run: declaration + source pack in; two sealed reader records, a disagreement
report, and a sealed reference record out. Nothing is overwritten; every file is hashed into the
registry. Usage via CLI: sofia run --declaration D.yaml --pack DIR --out engine/runs"""
import copy
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import checks, compare, outcome, pipeline, validate
from .components import TIERS, number
from .hashing import declaration_hash, sha256_file
from .llm import CallLog, Engine, prompt_hash
from .registry import Registry

JOBS = ["J1", "J2.1", "J2.2", "J2.3", "J2.4", "J3", "J4", "J5", "J6", "J7"]
DEFAULT_MODELS = {"J1": "haiku", "reader_A": "sonnet", "reader_B": "haiku", "J3": "haiku", "J4": "haiku",
                  "J5": "haiku", "J6": "haiku", "J7": "haiku"}


def _write(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"{path} exists: runs never overwrite")
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) if not isinstance(obj, str) else obj, encoding="utf-8")
    return path


def _commit() -> str | None:
    try:
        return subprocess.check_output(["git", "-C", str(Path(__file__).parent), "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return None


def evidence_fit(engine, model, record, pool_by_id, log, reader=""):
    """J5 (V-3): drop citations whose passage does not fit the claim; revert under-supported components."""
    sed = record["contradictions"][0]["sediment"]
    pairs = [{"component": k, "assertion_id": a, "passage": pool_by_id[a]["passage"], "claim": c.get("reasoning", "")}
             for k, c in sed.items() if c.get("status") == "filled" for a in c.get("support", []) if a in pool_by_id]
    if not pairs:
        return
    obj, errs = engine.call("J5", model, {"pairs": pairs, "output_contract": "JSON object: verdicts (array of "
                                          "{component, assertion_id, verdict: fits|partly|does_not_fit, note})"},
                            lambda o: [] if isinstance(o, dict) and "verdicts" in o else ["need verdicts"], label=f"V-3 {reader}")
    for v in (obj or {}).get("verdicts", []):
        if v.get("verdict") == "does_not_fit" and v.get("component") in sed:
            c = sed[v["component"]]
            if v.get("assertion_id") in c.get("support", []):
                c["support"].remove(v["assertion_id"])
                log.append({"test": "V-3", "component": v["component"], "removed": v["assertion_id"], "note": v.get("note")})
                if not c["support"] and TIERS.get(number(v["component"])) != "R":
                    sed[v["component"]] = {"status": "unknown", "if_unknown": "support removed by V-3: " + (v.get("note") or "")}


def abstention(engine, model, record, pool_by_id, log, reader=""):
    """J6 (V-13): revert RU/C/O components whose support is below their threshold."""
    sed = record["contradictions"][0]["sediment"]
    items = [{"component": k, "tier": TIERS.get(number(k)),
              "support": [{k2: pool_by_id[a].get(k2) for k2 in ("id", "evidence_type", "tier", "passage")}
                          for a in c.get("support", []) if a in pool_by_id]}
             for k, c in sed.items() if c.get("status") == "filled" and TIERS.get(number(k)) in ("RU", "C", "O")]
    if not items:
        return
    obj, _ = engine.call("J6", model, {"components": items, "output_contract": "JSON object: verdicts (array of "
                                       "{component, verdict: meets|below, missing})"},
                         lambda o: [] if isinstance(o, dict) and "verdicts" in o else ["need verdicts"], label=f"V-13 {reader}")
    for v in (obj or {}).get("verdicts", []):
        if v.get("verdict") == "below" and v.get("component") in sed:
            sed[v["component"]] = {"status": "unknown", "if_unknown": v.get("missing") or "below threshold (V-13)"}
            log.append({"test": "V-13", "component": v["component"], "reverted": True, "missing": v.get("missing")})


def run(client, rulebook, declaration_path, pack_dir, out_root, models=None, prices=None, registry_path=None, mode="api"):
    models = {**DEFAULT_MODELS, **(models or {})}
    decl_text = Path(declaration_path).read_text(encoding="utf-8")
    decl = json.loads(json.dumps(yaml.safe_load(decl_text), default=str))  # dates as ISO strings
    if decl.get("hash") and decl["hash"] != declaration_hash(decl_text):
        raise ValueError("V-19: declaration hash does not match its content")
    decl["hash"] = declaration_hash(decl_text)
    decl["cutoff_date"] = str(decl.get("cutoff_date"))
    event = decl.get("event_id") or decl.get("subject", {}).get("id", "EVENT")
    schema = rulebook.schema()
    prefix = "\n\n".join(f"=== {role} (SHA-256 {f['sha256']}) ===\n{rulebook.text(role)}"
                         for role, f in rulebook.files.items() if role != "lens_usa" or decl.get("lens"))
    log = CallLog(prices=prices or {})
    eng = Engine(client, prefix, log)
    reg = Registry(registry_path or Path(out_root) / "registry.sqlite")
    run_id = reg.start(event, rulebook.version, rulebook.fingerprints(),
                       {**models, "mode": mode}, {j: prompt_hash(j) for j in JOBS}, _commit())
    out = Path(out_root) / run_id
    try:
        _write(out / "declaration.yaml", decl_text)
        reg.add_artifact(run_id, "declaration", out / "declaration.yaml")
        captures = pipeline.load_pack(pack_dir)
        sources, pool, elements, norm_log = pipeline.normalize(eng, decl, captures, schema, models["J1"])
        _write(out / "assertion_pool.json", {"sources": sources, "assertions": pool, "elements": elements, "log": norm_log})
        reg.add_artifact(run_id, "pool", out / "assertion_pool.json")
        pool_by_id = {a["id"]: a for a in pool}

        from .standin import NeedResponse
        records, reader_logs, readings, pending = {}, {}, {}, []
        for reader in ("A", "B"):  # independent: a pending call in one reader never blocks the other
            try:
                readings[reader] = pipeline.read(eng, reader, models[f"reader_{reader}"], decl, pool_by_id, schema)
            except NeedResponse as e:
                pending.append(e.path)
        if pending:
            raise NeedResponse(pending)
        for reader in ("A", "B"):
            reading = readings[reader]
            rec = pipeline.assemble(f"{event}_{reader}", decl, sources, pool, elements, reading)
            fixes = []
            evidence_fit(eng, models["J5"], rec, pool_by_id, fixes, reader)
            abstention(eng, models["J6"], rec, pool_by_id, fixes, reader)
            k = rec["contradictions"][0]
            k["outcome"] = outcome.derive(k, reading["log"].get("gate1", {}).get("passed", True))
            rec["provenance"] = {"agents": [{"role": f"reader {reader}", "model": models[f'reader_{reader}'],
                                             "prompt_version": "doc 05 v0.1"}],
                                 "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                 "engine_commit": _commit(), "run_id": run_id, "mode": mode}
            res = validate.validate_record(rec, schema)
            reader_logs[reader] = {**reading["log"], "code_fixes": fixes, "validation": res,
                                   "uncited": checks.unsupported_citations(k["sediment"], set(pool_by_id))}
            records[reader] = rec
            _write(out / f"record_{reader}.json", rec)
            reg.add_artifact(run_id, f"record_{reader.lower()}", out / f"record_{reader}.json")

        rows = compare.compare(records["A"], records["B"])
        ca = records["A"]["contradictions"][0]["sediment"]["c22_conditions_of_transformation"].get("conditions", [])
        cb = records["B"]["contradictions"][0]["sediment"]["c22_conditions_of_transformation"].get("conditions", [])
        pairing = []
        if ca and cb:
            obj, _ = eng.call("J3", models["J3"], {"record_a_conditions": ca, "record_b_conditions": cb,
                                                    "output_contract": "JSON object: pairs (array of {record_a_condition, record_b_condition, note})"},
                              lambda o: [] if isinstance(o, dict) and "pairs" in o else ["need pairs"], label="pairing")
            pairing = (obj or {}).get("pairs", [])
        pairs = compare.status_pairs(ca, cb, pairing)
        need = [r for r in rows if r.get("needs") == "J4 reason check"]
        verdicts = {}
        if need:
            obj, _ = eng.call("J4", models["J4"], {"rows": [{k: r.get(k) for k in ("row", "label", "a", "b", "reason_a", "reason_b")} for r in need],
                                                   "output_contract": "JSON object: verdicts (object row -> compatible|incompatible), notes (object)"},
                              lambda o: [] if isinstance(o, dict) and "verdicts" in o else ["need verdicts"], label="reasons")
            verdicts = (obj or {}).get("verdicts", {})
        rows = compare.finalize(rows, verdicts, pairs)
        report = {"run_id": run_id, "summary": compare.summary(rows), "rows": rows, "reader_logs": reader_logs}
        _write(out / "disagreements.json", report)
        reg.add_artifact(run_id, "disagreements", out / "disagreements.json")

        disputed = [r for r in rows if r.get("match") == "NO MATCH"]
        reference = copy.deepcopy(records["A"])
        reference["id"] = f"{event}_REF"
        adjudication = {"rows": []}
        if disputed:
            obj, errs = eng.call("J7", models["J7"], {
                "record_a": records["A"], "record_b": records["B"], "disputed_rows": disputed,
                "output_contract": "JSON object: rows (array of {row, decision: A|B|third|Contested, answer, "
                                   "support (assertion IDs), note}), components (object: sediment key -> component "
                                   "per schema, for every row decided B or third)"},
                lambda o: [] if isinstance(o, dict) and "rows" in o else ["need rows"], label="adjudicate")
            adjudication = obj or {"rows": [], "errors": errs}
            ksed = reference["contradictions"][0]["sediment"]
            for r in adjudication.get("rows", []):
                key = r.get("row", "").split(".")[0]
                if r.get("decision") == "Contested":
                    reference["contradictions"][0]["contested_components"].append(key)
                elif r.get("decision") in ("B", "third") and key in ksed:
                    ksed[key] = (adjudication.get("components", {}).get(key)
                                 or records["B"]["contradictions"][0]["sediment"].get(key, ksed[key]))
        reference["condition_pairs"] = pairs
        rk = reference["contradictions"][0]
        rk["outcome"] = outcome.derive(rk, outcome.gate1_passed(reference))
        reference["provenance"]["agents"] = [{"role": "adjudicator", "model": models["J7"], "prompt_version": "doc 05 v0.1"}]
        _write(out / "adjudication.json", adjudication)
        _write(out / "reference_record.json", reference)
        reg.add_artifact(run_id, "adjudication", out / "adjudication.json")
        reg.add_artifact(run_id, "reference", out / "reference_record.json")

        run_log = {"memory_block": "absent", "mode": mode, "run_id": run_id, "rulebook": rulebook.fingerprints(),
                   "models": models, "calls": log.entries, "totals": log.totals(),
                   "reference_validation": validate.validate_record(reference, schema),
                   "refetch_check": "undetermined: no network (doc 05 §4)"}
        _write(out / "run_log.json", run_log)
        reg.add_artifact(run_id, "log", out / "run_log.json")
        reg.seal(run_id)
        return run_id, out
    except Exception:
        reg.fail(run_id)
        raise
    finally:
        reg.db.close()
