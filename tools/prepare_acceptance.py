"""Build the step-6 acceptance inputs: one source pack and one neutral run declaration per event.

Pack = the union of both Phase 1 readers' sealed captures (seat A + seat B, or HZ-W1 + blind),
renamed SRC-A01.. / SRC-B01.. and re-hashed. The declaration takes subject, window and cutoff from
the roster and states one neutral hypothesis, so no reader's motivated choices carry over.
Usage: python tools/prepare_acceptance.py /mnt/project-files /mnt/project-files/engine/acceptance
"""
import csv
import hashlib
import shutil
import sys
from pathlib import Path

root, out = Path(sys.argv[1]), Path(sys.argv[2])
roster = {r["id"]: r for r in csv.DictReader(open(root / "benchmark/04_Benchmark_Roster_v0.3.csv", encoding="utf-8"))}
LENS_USA = {"BM-021", "BM-055"}
packs = {
    "BM-055": [("A", root / "decomposition-protocol/worked-example-v0.5/sources"),
               ("B", root / "decomposition-protocol/worked-example-v0.5-blind/sources")],
}
for ev in ("BM-007", "BM-014", "BM-021", "BM-041", "BM-066"):
    packs[ev] = [(s, root / f"benchmark/BM-D2/seat_{s}/{ev}/{ev}_{s}_sources") for s in ("A", "B")]

for ev, parts in packs.items():
    d = out / ev
    pk = d / "pack"
    if d.exists():
        raise SystemExit(f"{d} exists: inputs are never overwritten")
    pk.mkdir(parents=True)
    sums, origin = [], []
    for tag, src in parts:
        for f in sorted(src.glob("SRC-*.md")):
            new = pk / f"SRC-{tag}{f.stem[4:]}.md"
            shutil.copyfile(f, new)
            h = hashlib.sha256(new.read_bytes()).hexdigest()
            sums.append(f"{h}  {new.name}")
            origin.append(f"| {new.name} | {f.relative_to(root)} | {h} |")
    (pk / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")
    (d / "PACK_ORIGIN.md").write_text("| Pack file | Copied from | SHA-256 |\n|---|---|---|\n" + "\n".join(origin) + "\n")
    r = roster[ev]
    lens = "[{lens_id: USA, version: '0.4'}]" if ev in LENS_USA else "[]"
    decl = f"""event_id: {ev}
benchmark: P2-ACCEPT
subject: {{id: {ev}, title: "{r['subject']}"}}
lenses: {lens}
lens: {"USA" if ev in LENS_USA else "none"}
scope_boundary:
  window: {r['window_start']} to {r['window_end']}, evidence only up to {r['cutoff_date']}
  geography: as named in the subject
  domains: []
cutoff_date: {r['cutoff_date']}
hypotheses:
  - "H1: The subject holds at least one contradiction that passes Gate 1. Refuted if no candidate passes V-4 to V-6 on the pack."
margins: {{election_rule: ER-COUNT/v0.2, margin: default}}
rule_set: Canon v0.5; Protocol v0.6; Schema v0.6; Ontology Spec v0.6 (masked copies, engine/rulebook-masked-v0.6); doc 05 v0.1
recursion_depth: 3
time_scale: conjuncture
declared_at: 2026-12-17T00:00:00Z
"""
    (d / "declaration.yaml").write_text(decl, encoding="utf-8")
    print(ev, len(sums), "captures")
