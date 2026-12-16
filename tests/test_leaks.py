from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_no_acceptance_event_terms_in_prompts():
    terms = [t.strip() for t in (ROOT / "tests/leak_terms.txt").read_text().splitlines()
             if t.strip() and not t.startswith("#")]
    hits = [(p.name, t) for p in (ROOT / "prompts").glob("*.txt") for t in terms
            if t.lower() in p.read_text(encoding="utf-8").lower()]
    assert hits == []
