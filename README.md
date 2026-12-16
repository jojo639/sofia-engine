# sofia-engine

The SOF.IA decomposition engine (Phase 2 of the technical roadmap): two independent model
readers, deterministic disagreement detection, evidence validation, an adjudicator on
disputed rows only, and versioned results.

**The LLM performs interpretation. This code enforces structure.**

- Plan: `engine/P2-01_Phase2_Plan_v0.2.md` in the project folder (approved 16 Dec 2026).
- Rulebook: Decomposition Protocol, schema, kit and Ontology Spec **v0.6** (frozen 16 Dec 2026),
  read by fingerprint from `rulebook/lock.json`. A hash mismatch stops a run.
- Run outputs go to the project folder `engine/runs/`; the registry is SQLite.

```
pip install -e .[dev]
sofia --rulebook-root /mnt/project-files validate path/to/record.json
pytest
```

## Build steps
0. v0.6 applied and frozen ✓
1. Skeleton: rulebook lock, schema validation, computed outcome (P-8), run registry, CLI ✓
2. Doc 05 Agent Instructions v0.1 ✓ (`prompts/` is synced from it by `tools/sync_prompts.py`)
3. Normalization (J1) and two readers (J2.1 to J2.4) ✓ code and tests
4. Disagreement detection (code + J3 pairing + J4 reasons), evidence fit (J5), abstention (J6) ✓ code and tests
5. Adjudicator (J7), reference record, sealed run folder and registry ✓ code and tests
6. Acceptance run (Hormuz + BM-007, 014, 021, 041, 066) — needs `ANTHROPIC_API_KEY` and a masked rulebook

All tests use a scripted fake model: they check the plumbing, never decomposition quality.

```
sofia --rulebook-root /mnt/project-files run --declaration decl.yaml --pack path/to/sources --out /mnt/project-files/engine/runs
```
