"""End-to-end wiring test with a scripted fake model. It checks plumbing (files, hashes,
registry, computed outcome), not decomposition quality."""
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from sofia import rulebook
from sofia.hashing import sha256_file
from sofia.registry import Registry
from sofia.run import run

ROOT = Path("/mnt/project-files")


class JobFake:
    def __init__(self):
        self.messages = self
        self.jobs = []

    def create(self, **kw):
        job = re.search(r"JOB (J[\d.]+)", kw["system"][1]["text"]).group(1)
        self.jobs.append(job)
        if job == "J1":
            body = {"sources": [], "elements": [], "assertions": [
                {"id": "A01", "source_id": "SRC-01", "passage": "closed the crossing", "claim": "c",
                 "claim_date": "2026-01-02", "speaker": "s", "layer": "Obs", "evidence_type": "ACT", "tier": "OFFICIAL"}]}
        elif job.startswith("J2"):
            body = {"components": {}, "gate1": {"passed": True}}
        else:
            body = {"verdicts": {}, "rows": [], "pairs": []}
        return NS(content=[NS(type="text", text=json.dumps(body))], stop_reason="end_turn",
                  usage=NS(input_tokens=10, output_tokens=5, cache_read_input_tokens=0, cache_creation_input_tokens=0))


@pytest.mark.skipif(not (ROOT / "decomposition-protocol").exists(), reason="rulebook not mounted")
def test_full_run_wiring(tmp_path):
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "SRC-01.md").write_text("The ministry closed the crossing on 2 January.")
    (pack / "SHA256SUMS.txt").write_text(f"{sha256_file(pack / 'SRC-01.md')}  SRC-01.md\n")
    decl = tmp_path / "decl.yaml"
    decl.write_text("event_id: TEST-1\nsubject: {id: TEST-1, title: test}\ncutoff_date: 2026-06-30\nhash: x\n")
    fake = JobFake()
    with pytest.raises(ValueError, match="V-19"):
        run(fake, rulebook.load(ROOT), decl, pack, tmp_path / "runs")
    decl.write_text("event_id: TEST-1\nsubject: {id: TEST-1, title: test}\ncutoff_date: 2026-06-30\n")
    run_id, out = run(fake, rulebook.load(ROOT), decl, pack, tmp_path / "runs2")
    assert run_id == "TEST-1-v1"
    for f in ("record_A.json", "record_B.json", "disagreements.json", "reference_record.json", "run_log.json"):
        assert (out / f).exists()
    log = json.loads((out / "run_log.json").read_text())
    assert log["memory_block"] == "absent" and log["totals"]["calls"] >= 9
    rec = json.loads((out / "record_A.json").read_text())
    assert rec["contradictions"][0]["outcome"] == "accepted_with_unknowns"
    assert Registry(tmp_path / "runs2" / "registry.sqlite").verify(run_id) == []
