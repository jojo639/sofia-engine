"""Outcome label, computed and never written by hand (protocol v0.6 §8.1, change P-8).

Order: Gate 1 not passed -> unresolved; a reader dispute on the Gate 1 set left open after
adjudication -> contested; any RU component unknown -> accepted_with_unknowns (O-tier unknowns
do not count); otherwise accepted.
"""
from .components import GATE1, TIERS, number


def derive(contradiction: dict, gate1_passed: bool = True) -> str:
    if not gate1_passed:
        return "unresolved"
    contested = {number(c) for c in contradiction.get("contested_components", [])
                 if isinstance(c, str) and c[:1] == "c" and c[1:3].isdigit()}
    if contested & GATE1:
        return "contested"
    for key, comp in contradiction.get("sediment", {}).items():
        if not (key[:1] == "c" and key[1:3].isdigit()):
            continue
        if TIERS.get(number(key)) == "RU" and comp.get("status") == "unknown":
            return "accepted_with_unknowns"
    return "accepted"


def gate1_passed(record: dict) -> bool:
    """Gate 1 tests (protocol §7, marked G1) all pass or flag; none fail."""
    g1 = {"V-1", "V-2", "V-3", "V-4", "V-5", "V-6", "V-14", "V-19"}
    for t in record.get("validation", {}).get("tests", []):
        if t.get("id") in g1 and t.get("result") == "fail":
            return False
    return True


def check(record: dict) -> list[str]:
    """Return mismatches between the written outcome and the computed one."""
    errs = []
    g1 = gate1_passed(record)
    for c in record.get("contradictions", []):
        want = derive(c, g1)
        if c.get("outcome") != want:
            errs.append(f"{c.get('id')}: outcome '{c.get('outcome')}' but computed '{want}' (protocol 8.1, P-8)")
    return errs
