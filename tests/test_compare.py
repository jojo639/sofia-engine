import copy
import json
from pathlib import Path

import pytest

from sofia import compare

HZ = Path("/mnt/project-files/decomposition-protocol/worked-example-v0.5/HZ-W1_record_v2.json")


@pytest.fixture
def rec():
    if not HZ.exists():
        pytest.skip("not mounted")
    return json.loads(HZ.read_text())


def test_identical_records_match_after_reason_check(rec):
    rows = compare.compare(rec, copy.deepcopy(rec))
    need = {r["row"] for r in rows if r.get("needs") == "J4 reason check"}
    conds = rec["contradictions"][0]["sediment"]["c22_conditions_of_transformation"]["conditions"]
    pairs = compare.status_pairs(conds, conds, [{"record_a_condition": c["id"], "record_b_condition": c["id"]} for c in conds])
    rows = compare.finalize(rows, {r: "compatible" for r in need}, pairs)
    assert all(r["match"] in ("MATCH", None) for r in rows)
    r22 = next(r for r in rows if r["row"].startswith("c22"))
    assert r22["summary"] == f"pairs matched on status: {len(conds)} of {len(conds)}; found by one: 0"


def test_same_answer_incompatible_reason_is_no_match(rec):
    rows = compare.finalize(compare.compare(rec, copy.deepcopy(rec)), {"c16_antagonism": "incompatible"}, [])
    r = next(r for r in rows if r["row"] == "c16_antagonism")
    assert r["match"] == "NO MATCH" and r["note"] == "same answer, incompatible reasons"


def test_unknown_is_not_compared(rec):
    b = copy.deepcopy(rec)
    b["contradictions"][0]["sediment"]["c20_stage"]["status"] = "unknown"
    rows = compare.compare(rec, b)
    r = next(r for r in rows if r["row"] == "c20_stage")
    assert r["compared"] is False and r["reason_not_compared"] == "unknown in B"


def test_found_by_one_is_listed_not_scored():
    a = [{"id": "K1", "status": "not_met"}, {"id": "K2", "status": "met"}]
    b = [{"id": "X1", "status": "not_met"}]
    pairs = compare.status_pairs(a, b, [{"record_a_condition": "K1", "record_b_condition": "X1"}])
    assert [p["status_match"] for p in pairs] == ["MATCH", "found_by_one"]
