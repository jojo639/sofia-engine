"""Disagreement detection (plan step 4). Code compares answers; J3 pairs conditions and J4
judges reasons on answer-matched rows. A row is MATCH only when the answers are equal AND the
reasons are compatible (protocol 3.5 match rule; P2-01 panel P1). Unknown is never compared."""

ROWS = [
    ("outcome", "Outcome (Gate 1)"),
    ("c10_object_of_opposition", "10 Object type"),
    ("c09_basis_of_opposition", "9 Basis type"),
    ("c06_aspect_a", "6 Aspect A type"),
    ("c07_aspect_b", "7 Aspect B type"),
    ("c02_scope", "2 Scope (L2)"),
    ("c16_antagonism", "16 Antagonism"),
    ("c17_leading_aspect", "17 Leading aspect"),
    ("c18_opposing_aspect", "18 Opposing aspect"),
    ("c20_stage", "20 Stage"),
    ("c20_stage.entry_date", "20 Entry date"),
    ("c22_conditions_of_transformation", "22 Conditions by content"),
    ("rank", "24 Rank"),
]


BASIS_WORDS = {"resource rivalry": "BA-RIV", "authority / control": "BA-AUT", "authority/control": "BA-AUT",
               "rule or institutional order": "BA-RUL", "territory": "BA-TER", "recognition / identity": "BA-REC",
               "recognition/identity": "BA-REC"}


def _norm(row, ans):
    """Vocabulary normalisation (Ontology §3): a label and its code are the same answer."""
    if ans is None:
        return None
    a = str(ans).strip()
    if row == "c09_basis_of_opposition":
        return BASIS_WORDS.get(a.lower(), a)
    return a


def _k(record):
    return record["contradictions"][0]


def _scope_l2(answer: str) -> set:
    return {".".join(n.strip().split(".")[:2]) for n in str(answer).split(";") if n.strip()}


def _rank(record):
    sp = (_k(record).get("system_position") or {}).get("c24_principal_contradiction") or {}
    if sp.get("status") == "filled":
        return str(sp.get("answer") or sp.get("value"))
    for lr in _k(record).get("lens_readings", []):
        r = (lr.get("system_rank") or {}).get("rank")
        if r is not None:
            return str(r)
    return None


def answer(record, row):
    k = _k(record)
    if row == "outcome":
        return k.get("outcome"), ""
    if row == "rank":
        return _rank(record), ""
    if row == "c20_stage.entry_date":
        c = k["sediment"].get("c20_stage", {})
        return (c.get("entry_date") if c.get("status") == "filled" else None), c.get("answer_reason", "")
    c = k["sediment"].get(row, {})
    if c.get("status") != "filled":
        return None, ""
    return c.get("answer"), c.get("answer_reason", c.get("reasoning", ""))


def compare(rec_a: dict, rec_b: dict) -> list[dict]:
    """Answer-level comparison. Returns rows; J3/J4 results are merged in by `finalize`."""
    out = []
    for row, label in ROWS:
        if row == "c22_conditions_of_transformation":
            out.append({"row": row, "label": label, "compared": True, "answer_match": None,
                        "needs": "J3 condition pairing"})
            continue
        (aa, ra), (ab, rb) = answer(rec_a, row), answer(rec_b, row)
        if aa is None or ab is None:
            out.append({"row": row, "label": label, "compared": False, "a": aa, "b": ab,
                        "reason_not_compared": "unknown in " + ("both" if aa is None and ab is None else ("A" if aa is None else "B"))})
            continue
        same = bool(_scope_l2(aa) & _scope_l2(ab)) if row == "c02_scope" else _norm(row, aa) == _norm(row, ab)
        out.append({"row": row, "label": label, "compared": True, "a": aa, "b": ab, "reason_a": ra, "reason_b": rb,
                    "answer_match": same, "needs": "J4 reason check" if same and (ra or rb) else None})
    # status of every sediment component
    sa, sb = _k(rec_a)["sediment"], _k(rec_b)["sediment"]
    diffs = {key: (sa.get(key, {}).get("status"), sb.get(key, {}).get("status"))
             for key in sorted(set(sa) | set(sb)) if sa.get(key, {}).get("status") != sb.get(key, {}).get("status")}
    out.append({"row": "status", "label": "Status of every sediment component", "compared": True,
                "answer_match": not diffs, "differences": diffs, "needs": None})
    return out


def finalize(rows: list[dict], reason_verdicts: dict, condition_pairs: list | None) -> list[dict]:
    """Merge J4 verdicts {row: 'compatible'|'incompatible'} and J3 pairs; set MATCH / NO MATCH."""
    for r in rows:
        if r["row"] == "c22_conditions_of_transformation":
            pairs = condition_pairs or []
            m = [p for p in pairs if p["status_match"] != "found_by_one"]
            n = sum(p["status_match"] == "MATCH" for p in m)
            k = sum(p["status_match"] == "found_by_one" for p in pairs)
            r.update(condition_pairs=pairs, summary=f"pairs matched on status: {n} of {len(m)}; found by one: {k}",
                     match="MATCH" if m and n == len(m) and k == 0 else "NO MATCH")
            continue
        if not r["compared"]:
            r["match"] = None
            continue
        if r.get("needs") == "J4 reason check":
            v = reason_verdicts.get(r["row"])
            r["reason_verdict"] = v
            r["match"] = "MATCH" if v == "compatible" else "NO MATCH"
            if v == "incompatible":
                r["note"] = "same answer, incompatible reasons"
        else:
            r["match"] = "MATCH" if r["answer_match"] else "NO MATCH"
    return rows


def status_pairs(cond_a: list, cond_b: list, pairing: list) -> list[dict]:
    """J3 returns which condition IDs pair; status match is computed here, never by the model."""
    sa = {c["id"]: c.get("status") for c in cond_a}
    sb = {c["id"]: c.get("status") for c in cond_b}
    out, used_a, used_b = [], set(), set()
    for p in pairing:
        a, b = p.get("record_a_condition"), p.get("record_b_condition")
        if a in sa and b in sb and a not in used_a and b not in used_b:
            used_a.add(a); used_b.add(b)
            out.append({"record_a_condition": a, "record_b_condition": b,
                        "status_match": "MATCH" if sa[a] == sb[b] else "NO MATCH", "note": p.get("note", "")})
    out += [{"record_a_condition": a, "record_b_condition": None, "status_match": "found_by_one"} for a in sa if a not in used_a]
    out += [{"record_a_condition": None, "record_b_condition": b, "status_match": "found_by_one"} for b in sb if b not in used_b]
    return out


def summary(rows: list[dict]) -> str:
    compared = [r for r in rows if r.get("match")]
    n = sum(r["match"] == "MATCH" for r in compared)
    return f"{n} of {len(compared)} rows compared match; not compared: " + \
        (", ".join(r["label"] for r in rows if r.get("match") is None) or "none")
