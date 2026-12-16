import json
import os
from pathlib import Path

import pytest

from sofia import outcome, rulebook, validate
from sofia.hashing import declaration_hash, sha256_text
from sofia.registry import Registry

ROOT = Path(os.environ.get("SOFIA_RULEBOOK_ROOT", "/mnt/project-files"))
HZ = ROOT / "decomposition-protocol/worked-example-v0.5/HZ-W1_record_v2.json"
needs_root = pytest.mark.skipif(not (ROOT / "decomposition-protocol").exists(), reason="rulebook root not mounted")


def test_declaration_hash_ignores_hash_line_and_crlf():
    a = "a: 1\nb: 2\nhash: x\n"
    b = "a: 1\r\nb: 2\r\nhash: something-else\r\n"
    assert declaration_hash(a) == declaration_hash(b) == sha256_text("a: 1\nb: 2\n")


def _c(statuses, contested=()):
    return {"id": "K1", "sediment": {k: {"status": v} for k, v in statuses.items()},
            "contested_components": list(contested)}


def test_outcome_order():
    full = {"c01_process": "filled", "c19_uneven_development": "filled", "c13_mutual_penetration": "unknown"}
    assert outcome.derive(_c(full)) == "accepted"  # O-tier unknown does not count
    ru = dict(full, c19_uneven_development="unknown")
    assert outcome.derive(_c(ru)) == "accepted_with_unknowns"
    assert outcome.derive(_c(ru, ["c14_struggle"])) == "contested"
    assert outcome.derive(_c(ru, ["c20_stage"])) == "accepted_with_unknowns"  # not in Gate 1 set
    assert outcome.derive(_c(full), gate1_passed=False) == "unresolved"


def test_registry_never_overwrites(tmp_path):
    reg = Registry(tmp_path / "r.sqlite")
    f = tmp_path / "rec.json"
    f.write_text("{}")
    r1 = reg.start("BM-055", "0.6", {"protocol": "x"}, {"reader_a": "m"}, {"reader_a": "p"})
    reg.add_artifact(r1, "record_a", f)
    reg.seal(r1)
    with pytest.raises(Exception):
        reg.fail(r1)
    r2 = reg.start("BM-055", "0.6", {"protocol": "x"}, {"reader_a": "m"}, {"reader_a": "p"})
    assert r2 == "BM-055-v2"
    f.write_text('{"edited": true}')
    assert reg.verify(r1) == ["record_a: " + str(f)]


@needs_root
def test_rulebook_fingerprints_match():
    rb = rulebook.load(ROOT)
    assert rb.version == "0.6" and "schema" in rb.fingerprints()


@needs_root
def test_hormuz_reference_record_is_valid_under_v06():
    rb = rulebook.load(ROOT)
    rec = json.loads(HZ.read_text())
    rec["protocol_version"] = "0.6"
    res = validate.validate_record(rec, rb.schema())
    assert res == {"V-1": [], "P-8": []}
