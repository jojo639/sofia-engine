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
    sub.add_parser("run", help="decompose an event (built in step 3)")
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
    if a.cmd == "run":
        print("Not built yet: step 3 of the Phase 2 plan.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
