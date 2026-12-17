"""Pipeline tests with a scripted fake client: no model is called, no result is invented."""
import json
from types import SimpleNamespace as NS

import pytest

from sofia import llm, pipeline

SCHEMA_STUB = None


class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        text = self.replies.pop(0)
        return NS(content=[NS(type="text", text=text)], stop_reason="end_turn",
                  usage=NS(input_tokens=100, output_tokens=50, cache_read_input_tokens=90, cache_creation_input_tokens=0))


@pytest.fixture
def schema():
    import pathlib
    p = pathlib.Path("/mnt/project-files/decomposition-protocol/02_Decomposition_Protocol_v0.6_schema.json")
    if not p.exists():
        pytest.skip("rulebook not mounted")
    return json.loads(p.read_text())


def _assertion(i, passage, date="2026-01-02", src="SRC-01"):
    return {"id": f"A{i:02d}", "source_id": src, "passage": passage, "claim": "c", "claim_date": date,
            "speaker": "s", "layer": "Obs", "evidence_type": "ACT", "tier": "OFFICIAL"}


def test_call_retries_once_then_returns_errors():
    c = FakeClient(["not json", "still not json"])
    eng = llm.Engine(c, "RULEBOOK")
    obj, errs = eng.call("J3", "haiku", {"x": 1})
    assert obj is None and errs and len(c.calls) == 2
    assert c.calls[0]["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert eng.log.entries[0]["cost_usd"] is None  # no price table: no invented cost


def test_cost_only_from_price_table():
    log = llm.CallLog(prices={"claude-haiku-5-5": {"in": 1.0, "out": 2.0, "cache_read": 0.1}})
    eng = llm.Engine(FakeClient(['{"ok": true}']), "R", log)
    eng.call("J3", "haiku", {})
    assert log.entries[0]["cost_usd"] == round((100 * 1 + 50 * 2 + 90 * 0.1) / 1e6, 4)


def test_normalize_drops_invented_and_late_passages(schema):
    captures = {"SRC-01": "The ministry closed the crossing on 2 January."}
    out = {"sources": [], "elements": [], "assertions": [
        _assertion(1, "closed the crossing on 2 January"),
        _assertion(2, "a passage that is not in the capture"),
        _assertion(3, "The ministry closed", date="2027-01-01")]}
    eng = llm.Engine(FakeClient([json.dumps(out), json.dumps(out)]), "R")
    _, kept, _, log = pipeline.normalize(eng, {"cutoff_date": "2026-06-30"}, captures, schema)
    assert [a["id"] for a in kept] == ["B1-A01"]
    assert {d["id"]: d["reason"] for d in log["dropped_assertions"]} == {
        "B1-A02": "passage not found in capture (V-2)", "B1-A03": "dated after cutoff"}


def test_reader_marks_unknown_after_failed_retry_and_outcome_is_computed(schema):
    bad = json.dumps({"components": {}, "gate1": {"passed": True}})
    eng = llm.Engine(FakeClient([bad] * 8), "R")
    reading = pipeline.read(eng, "A", "sonnet", {"cutoff_date": "2026-06-30"}, {}, schema)
    assert "c17_leading_aspect" in reading["log"]["unknown_after_retry"]
    rec = pipeline.assemble("T-1", {"cutoff_date": "2026-06-30"}, [], [], [], reading)
    assert rec["contradictions"][0]["outcome"] == "accepted_with_unknowns"


def test_readers_never_see_each_other(schema):
    bad = json.dumps({"components": {}, "gate1": {"passed": True}})
    ca, cb = FakeClient([bad] * 8), FakeClient([bad] * 8)
    pipeline.read(llm.Engine(ca, "R"), "A", "sonnet", {"cutoff_date": "2026-06-30"}, {}, schema)
    pipeline.read(llm.Engine(cb, "R"), "B", "haiku", {"cutoff_date": "2026-06-30"}, {}, schema)
    for call in cb.calls:
        assert "reader A" not in json.dumps(call["messages"])
