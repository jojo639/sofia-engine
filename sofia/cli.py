"""Command line: `sofia validate`, `sofia hash-declaration`, `sofia runs`, `sofia run` (step 3)."""
import argparse
import json
import sys

from . import rulebook, validate
from .hashing import declaration_hash
from .registry import Registry


def main(argv=None):
    p = argparse.ArgumentParser(prog="sofia")
    p.add_argument("--rulebook-root", default=".", help="folder holding the rulebook files named in rulebook/lock.json")
    p.add_argument("--rulebook-version", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="schema (V-1) and computed outcome (P-8) checks on a record")
    v.add_argument("record")
    h = sub.add_parser("hash-declaration", help="kit rule 14 hash of a run declaration")
    h.add_argument("declaration")
    r = sub.add_parser("runs", help="list runs in the registry")
    r.add_argument("--db", default="runs/registry.sqlite")
    rn = sub.add_parser("run", help="decompose an event: two readers, disagreements, adjudication")
    rn.add_argument("--declaration", required=True)
    rn.add_argument("--pack", required=True, help="sealed source pack folder (SRC-*.md, SHA256SUMS.txt)")
    rn.add_argument("--out", default="runs")
    rn.add_argument("--reader-b", default="haiku", help="model for Reader B (plan P2-01 bar)")
    rn.add_argument("--prices", default=None, help="JSON price table, $/Mtok per model id")
    sd = sub.add_parser("standin", help="one pass of a stand-in run: answers come from files written by Claude sessions")
    sd.add_argument("--event-dir", required=True, help="folder with declaration.yaml, pack/, standin/")
    sd.add_argument("--out", required=True, help="where the finished run is written")
    sd.add_argument("--reader-b", default="haiku")
    a = p.parse_args(argv)

    if a.cmd == "validate":
        rb = rulebook.load(a.rulebook_root, a.rulebook_version)
        res = validate.validate_record(validate.load_json(a.record), rb.schema())
        print(json.dumps(res, indent=2))
        return 0 if not any(res.values()) else 1
    if a.cmd == "hash-declaration":
        print(declaration_hash(open(a.declaration, encoding="utf-8").read()))
        return 0
    if a.cmd == "runs":
        for row in Registry(a.db).runs():
            print("\t".join(map(str, row)))
        return 0
    if a.cmd == "standin":
        import shutil, tempfile
        from pathlib import Path
        from .run import run
        from .standin import FileClient, NeedResponse
        rb = rulebook.load(a.rulebook_root, a.rulebook_version or "0.6-masked")
        ed = Path(a.event_dir)
        fc = FileClient(ed / "standin")
        tmp = Path(tempfile.mkdtemp())
        try:
            run(fc, rb, ed / "declaration.yaml", ed / "pack", tmp / "runs", models={"reader_B": a.reader_b}, mode="standin")
        except NeedResponse:
            print(json.dumps({"status": "pending", "requests": sorted({str(x) for x in fc.pending})}, indent=1))
            return 3
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        run_id, out = run(FileClient(ed / "standin"), rb, ed / "declaration.yaml", ed / "pack", a.out,
                          models={"reader_B": a.reader_b}, mode="standin")
        print(json.dumps({"status": "complete", "run_id": run_id, "out": str(out)}))
        return 0
    if a.cmd == "run":
        import anthropic
        from .run import run
        rb = rulebook.load(a.rulebook_root, a.rulebook_version)
        prices = json.load(open(a.prices)) if a.prices else None
        run_id, out = run(anthropic.Anthropic(), rb, a.declaration, a.pack, a.out,
                          models={"reader_B": a.reader_b}, prices=prices)
        print(run_id, out)
        return 0


if __name__ == "__main__":
    sys.exit(main())
