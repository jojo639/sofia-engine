"""Stand-in mode: Claude sessions answer the engine's model calls through files, when no API key
is available. The engine code is unchanged; only the transport differs. Each request file holds
exactly what the API call would carry (job text, run input, retry errors), minus the rulebook
prefix, which the stand-in reads from the locked rulebook files. Runs made this way are labelled
`standin` in the registry and the run log: the live API path is not tested by them."""
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS


class NeedResponse(Exception):
    def __init__(self, path):
        super().__init__(str(path))
        self.path = path


def _slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")


class FileClient:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        (self.folder / "requests").mkdir(parents=True, exist_ok=True)
        (self.folder / "responses").mkdir(parents=True, exist_ok=True)
        self.messages = self
        self.pending = []

    def create(self, model, system, messages, **_):
        job = re.search(r"JOB (J[\d.]+)", system[1]["text"]).group(1)
        label = json.loads(messages[0]["content"]).get("_label", "")
        attempt = 1 + (len(messages) - 1) // 2
        key = f"{job}_{_slug(label)}_a{attempt}"
        resp = self.folder / "responses" / f"{key}.json"
        if resp.exists():
            return NS(content=[NS(type="text", text=resp.read_text(encoding="utf-8"))], stop_reason="end_turn",
                      usage=NS(input_tokens=0, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0))
        req = self.folder / "requests" / f"{key}.json"
        if not req.exists():
            req.write_text(json.dumps({
                "job": job, "label": label, "model": model, "attempt": attempt,
                "instruction": system[1]["text"],
                "run_input": json.loads(messages[0]["content"]),
                "retry_errors": messages[-1]["content"] if attempt > 1 else None,
                "previous_output": messages[-2]["content"] if attempt > 1 else None,
                "write_response_to": str(resp)}, indent=1, ensure_ascii=False), encoding="utf-8")
        self.pending.append(req)
        raise NeedResponse(req)
