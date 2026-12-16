"""Versioned run registry (SQLite). Nothing is overwritten: a change is a new version.

Every run stores: event, record version, protocol version, rulebook fingerprints, models,
prompt hashes, engine commit, and the SHA-256 of every artifact it wrote.
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .hashing import sha256_file

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  event_id TEXT NOT NULL,
  record_version INTEGER NOT NULL,
  previous_run_id TEXT,
  protocol_version TEXT NOT NULL,
  rulebook TEXT NOT NULL,         -- JSON: role -> sha256
  models TEXT NOT NULL,           -- JSON: job -> model id
  prompts TEXT NOT NULL,          -- JSON: job -> sha256 of prompt text
  engine_commit TEXT,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL,           -- running | sealed | failed
  UNIQUE (event_id, record_version)
);
CREATE TABLE IF NOT EXISTS artifacts (
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  kind TEXT NOT NULL,             -- declaration | record_a | record_b | disagreements | reference | log | seal
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  PRIMARY KEY (run_id, kind)
);
CREATE TRIGGER IF NOT EXISTS sealed_runs_are_final
BEFORE UPDATE ON runs WHEN OLD.status = 'sealed'
BEGIN SELECT RAISE(ABORT, 'sealed runs are never edited; write a new version'); END;
CREATE TRIGGER IF NOT EXISTS artifacts_append_only
BEFORE UPDATE ON artifacts
BEGIN SELECT RAISE(ABORT, 'artifacts are append-only'); END;
"""


class Registry:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def next_version(self, event_id: str) -> int:
        row = self.db.execute("SELECT MAX(record_version) FROM runs WHERE event_id=?", (event_id,)).fetchone()
        return (row[0] or 0) + 1

    def start(self, event_id, protocol_version, rulebook, models, prompts, engine_commit=None):
        version = self.next_version(event_id)
        prev = self.db.execute(
            "SELECT run_id FROM runs WHERE event_id=? AND record_version=?", (event_id, version - 1)).fetchone()
        run_id = f"{event_id}-v{version}"
        self.db.execute(
            "INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, event_id, version, prev[0] if prev else None, protocol_version,
             json.dumps(rulebook, sort_keys=True), json.dumps(models, sort_keys=True),
             json.dumps(prompts, sort_keys=True), engine_commit,
             datetime.now(timezone.utc).isoformat(timespec="seconds"), "running"))
        self.db.commit()
        return run_id

    def add_artifact(self, run_id, kind, path):
        self.db.execute("INSERT INTO artifacts VALUES (?,?,?,?)", (run_id, kind, str(path), sha256_file(path)))
        self.db.commit()

    def seal(self, run_id):
        self.db.execute("UPDATE runs SET status='sealed' WHERE run_id=?", (run_id,))
        self.db.commit()

    def fail(self, run_id):
        self.db.execute("UPDATE runs SET status='failed' WHERE run_id=?", (run_id,))
        self.db.commit()

    def verify(self, run_id) -> list[str]:
        """Re-hash every artifact of a run; return the ones that changed on disk."""
        bad = []
        for kind, path, digest in self.db.execute(
                "SELECT kind, path, sha256 FROM artifacts WHERE run_id=?", (run_id,)):
            if not Path(path).exists() or sha256_file(path) != digest:
                bad.append(f"{kind}: {path}")
        return bad

    def runs(self):
        return self.db.execute(
            "SELECT run_id, status, protocol_version, created_at FROM runs ORDER BY created_at").fetchall()
