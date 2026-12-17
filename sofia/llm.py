"""Model calls. One place for: the cached rulebook prefix (layer 1), shared rules (layer 2),
the job text (layer 3), JSON parsing with one bounded retry, and the per-call log line.

Cost is computed only from a price table you supply (config/prices.json); the engine never
assumes prices.
"""
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from .hashing import sha256_text

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
MODELS = {"sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5", "opus": "claude-opus-5-5"}


def job_text(job: str) -> str:
    return (PROMPTS / f"{job}.txt").read_text(encoding="utf-8")


def prompt_hash(job: str) -> str:
    return sha256_text(job_text("L2_shared") + "\n" + job_text(job))


class ModelOutputError(RuntimeError):
    pass


@dataclass
class CallLog:
    entries: list = field(default_factory=list)
    prices: dict = field(default_factory=dict)  # model -> {"in": $/Mtok, "out": $/Mtok, "cache_read": $/Mtok, "cache_write": $/Mtok}

    def add(self, **kw):
        p = self.prices.get(kw["model"])
        if p:
            kw["cost_usd"] = round(
                (kw["input_tokens"] * p["in"] + kw["output_tokens"] * p["out"]
                 + kw.get("cache_read_tokens", 0) * p.get("cache_read", p["in"])
                 + kw.get("cache_write_tokens", 0) * p.get("cache_write", p["in"])) / 1e6, 4)
        else:
            kw["cost_usd"] = None
        self.entries.append(kw)

    def totals(self):
        t = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "calls": len(self.entries)}
        for e in self.entries:
            for k in ("input_tokens", "output_tokens", "cache_read_tokens"):
                t[k] += e.get(k, 0)
        costs = [e["cost_usd"] for e in self.entries]
        t["cost_usd"] = round(sum(costs), 4) if costs and None not in costs else None
        return t


def parse_json(text: str):
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    body = m.group(1) if m else text
    start = min([i for i in (body.find("{"), body.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise ModelOutputError("no JSON in output")
    return json.loads(body[start:])


class Engine:
    """Wraps an Anthropic-style client: anything with .messages.create(**kw)."""

    def __init__(self, client, rulebook_prefix: str, log: CallLog | None = None, max_tokens: int = 32000):
        self.client = client
        self.prefix = rulebook_prefix
        self.log = log or CallLog()
        self.max_tokens = max_tokens

    def call(self, job: str, model: str, run_input: dict, check=None, label: str = ""):
        """Run one job. `check(obj)` returns a list of errors; on errors, one retry with them."""
        system = [
            {"type": "text", "text": self.prefix, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": job_text("L2_shared") + "\n\nJOB " + job + "\n" + job_text(job)},
        ]
        messages = [{"role": "user", "content": json.dumps({**run_input, "_label": label}, ensure_ascii=False)}]
        for attempt in (1, 2):
            t0 = time.time()
            resp = self.client.messages.create(model=MODELS.get(model, model), max_tokens=self.max_tokens,
                                               system=system, messages=messages)
            text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
            u = resp.usage
            self.log.add(job=job, label=label, model=MODELS.get(model, model), attempt=attempt,
                         prompt_sha256=prompt_hash(job), input_sha256=sha256_text(messages[0]["content"]),
                         output_sha256=sha256_text(text),
                         input_tokens=getattr(u, "input_tokens", 0), output_tokens=getattr(u, "output_tokens", 0),
                         cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                         cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
                         stop_reason=getattr(resp, "stop_reason", None), seconds=round(time.time() - t0, 1))
            try:
                obj = parse_json(text)
                errors = check(obj) if check else []
            except (ValueError, ModelOutputError) as e:
                obj, errors = None, [f"output is not valid JSON: {e}"]
            if not errors:
                return obj, []
            if attempt == 1:
                messages = messages + [{"role": "assistant", "content": text},
                                       {"role": "user", "content": "Your output failed these checks. Return the corrected JSON only.\n"
                                        + "\n".join(errors[:50])}]
        return obj, errors
