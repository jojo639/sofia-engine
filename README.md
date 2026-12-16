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
2. Doc 05 Agent Instructions (prompts) — next
3. Normalization and two readers
4. Disagreement detection and evidence validation
5. Adjudicator and versioned results
6. Acceptance run (Hormuz + BM-007, 014, 021, 041, 066)
