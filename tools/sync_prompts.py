"""Copy the job texts (layer 2 and 3) from doc 05 into prompts/, so the engine and the
document can never drift apart. Usage: python tools/sync_prompts.py /mnt/project-files/engine/05_Agent_Instructions_v0.1.md"""
import json
import re
import sys
from pathlib import Path

from_doc = Path(sys.argv[1])
text = from_doc.read_text(encoding="utf-8")
out = Path(__file__).resolve().parent.parent / "prompts"
out.mkdir(exist_ok=True)

# Shared rules: the first code block after "## 2".
sec2 = text.split("## 2 ·", 1)[1]
blocks = {"L2_shared": re.search(r"```\n(.*?)```", sec2, re.S).group(1)}
# Job blocks: the first code block after each job heading (### J1, **J2.1 ..., ### J3 ...).
for m in re.finditer(r"(?:### (J[13-9])|\*\*(J2\.\d))[^\n]*\n(.*?)```\n(.*?)```", text, re.S):
    job = m.group(1) or m.group(2)
    if job == "J2":
        continue
    blocks.setdefault(job, m.group(4))
for name, body in blocks.items():
    (out / f"{name}.txt").write_text(body, encoding="utf-8")
(out / "SOURCE.json").write_text(json.dumps({"document": from_doc.name, "jobs": sorted(blocks)}, indent=2))
print(sorted(blocks))
