"""Load the frozen rulebook by fingerprint. A run always names the exact rulebook it used.

`rulebook/lock.json` lists each file with its SHA-256. Files are read from a rulebook root
(the project's shared folder, or a local copy). A hash mismatch stops the run.
"""
import json
from dataclasses import dataclass
from pathlib import Path

from .hashing import sha256_file

LOCK = Path(__file__).resolve().parent.parent / "rulebook" / "lock.json"


class RulebookMismatch(RuntimeError):
    pass


@dataclass(frozen=True)
class Rulebook:
    version: str
    root: Path
    files: dict  # role -> {"path": relative path, "sha256": hex}

    def path(self, role: str) -> Path:
        return self.root / self.files[role]["path"]

    def text(self, role: str) -> str:
        return self.path(role).read_text(encoding="utf-8")

    def schema(self) -> dict:
        return json.loads(self.text("schema"))

    def fingerprints(self) -> dict:
        return {role: f["sha256"] for role, f in self.files.items()}


def load(root: str | Path, version: str | None = None, lock_path: Path = LOCK, verify: bool = True) -> Rulebook:
    lock = json.loads(Path(lock_path).read_text())
    version = version or lock["default"]
    entry = lock["versions"][version]
    rb = Rulebook(version=version, root=Path(root), files=entry["files"])
    if verify:
        bad = []
        for role, f in rb.files.items():
            p = rb.path(role)
            if not p.exists():
                bad.append(f"{role}: missing {p}")
            elif sha256_file(p) != f["sha256"]:
                bad.append(f"{role}: hash mismatch {p}")
        if bad:
            raise RulebookMismatch("; ".join(bad))
    return rb
