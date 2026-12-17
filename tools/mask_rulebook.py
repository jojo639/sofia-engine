"""Masked rulebook for acceptance runs (kit v0.6 §6, protocol RV-18).

Cuts by section where a section is a worked reading (Ontology §14), uses the BM-D2 masked Canon
(Hormuz examples cut), and replaces the names of the six acceptance events in rule texts with
"[roster event]", so a rule keeps its content but no longer points at an event's answer.
Writes the files, INPUT_CHANGE_LOG.md and a lock entry. Usage:
  python tools/mask_rulebook.py /mnt/project-files /mnt/project-files/engine/rulebook-masked-v0.6
"""
import hashlib
import json
import re
import sys
from pathlib import Path

root, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
NAMES = re.compile(r"BM-0(?:55|07|14|21|41|66)\b|Strait of Hormuz|Hormuz", re.I)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
log = []


def mask_names(text):
    n = len(NAMES.findall(text))
    return NAMES.sub("[roster event]", text), n


def write(name, text, src, what):
    p = out / name
    p.write_text(text, encoding="utf-8")
    log.append((name, src, what, sha(root / src), sha(p)))
    return p


# Protocol: names only.
src = "decomposition-protocol/02_Decomposition_Protocol_v0.6.md"
t, n = mask_names((root / src).read_text(encoding="utf-8"))
write("02_Decomposition_Protocol_v0.6_masked.md", t, src, f"{n} event names replaced by [roster event]")

# Ontology: cut §14 by section, then names.
src = "ontology-spec/03_Ontology_Spec_v0.6.md"
t = (root / src).read_text(encoding="utf-8")
a = t.index("## 14 · Validation on the Phase 1 worked example")
b = t.index("## 15 · Open issues")
t = t[:a] + "## 14 · [Cut for blind runs: worked validation on a roster event]\n\n" + t[b:]
t, n = mask_names(t)
write("03_Ontology_Spec_v0.6_masked.md", t, src, f"§14 cut by section; {n} event names replaced")

# Canon: the BM-D2 masked copy (Hormuz examples cut by section), then names.
src = "benchmark/BM-D2/inputs/01_Canon_v0.5_masked.md"
t, n = mask_names((root / src).read_text(encoding="utf-8"))
write("01_Canon_v0.5_masked.md", t, src, f"BM-D2 masked copy; {n} remaining names replaced")

# Kit: names only.
src = "benchmark/04_Annotation_Kit_v0.6.md"
t, n = mask_names((root / src).read_text(encoding="utf-8"))
write("04_Annotation_Kit_v0.6_masked.md", t, src, f"{n} event names replaced")

# Schema and lens config: unchanged copies (lens config hash must stay equal; logged judgement as in BM-D2).
for src, name in (("decomposition-protocol/02_Decomposition_Protocol_v0.6_schema.json", "02_Decomposition_Protocol_v0.6_schema.json"),
                  ("ontology-spec/03_USA_Lens_Config_v0.4.json", "03_USA_Lens_Config_v0.4.json")):
    write(name, (root / src).read_text(encoding="utf-8"), src, "unchanged")

lines = ["# Masked rulebook v0.6 · input change log (kit v0.6 §6)", "",
         "| File | Source | What changed | SHA-256 before → after |", "|---|---|---|---|"]
lines += [f"| `{n}` | `{s}` | {w} | {b[:8]}…{b[-4:]} → {a[:8]}…{a[-4:]} |" for n, s, w, b, a in log]
lines += ["", "**Judgement, logged (not a cut):** the USA lens configuration names an out-of-scope case from the "
          "2026 run on a roster event. It is kept unchanged, as in BM-D2, because run declarations cite its hash. "
          "It gives no reading of any acceptance event's components."]
(out / "INPUT_CHANGE_LOG.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
rel = out.relative_to(root)
files = {"protocol": "02_Decomposition_Protocol_v0.6_masked.md", "schema": "02_Decomposition_Protocol_v0.6_schema.json",
         "kit": "04_Annotation_Kit_v0.6_masked.md", "ontology": "03_Ontology_Spec_v0.6_masked.md",
         "lens_usa": "03_USA_Lens_Config_v0.4.json", "canon": "01_Canon_v0.5_masked.md"}
print(json.dumps({k: {"path": f"{rel}/{v}", "sha256": sha(out / v)} for k, v in files.items()}, indent=2))
