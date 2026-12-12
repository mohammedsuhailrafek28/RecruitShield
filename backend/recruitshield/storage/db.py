"""SQLite evidence store (stdlib sqlite3; one file, no server)."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path

from ..core.schemas import Investigation, InvestigationRequest

DEFAULT_DB = Path(__file__).resolve().parents[3] / "data" / "recruitshield.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (
  investigation_id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL,
  request_json TEXT NOT NULL,
  result_json TEXT
);
CREATE TABLE IF NOT EXISTS evidence (
  evidence_id TEXT NOT NULL,
  investigation_id TEXT NOT NULL REFERENCES investigations(investigation_id) ON DELETE CASCADE,
  claim_id TEXT,
  dimension TEXT,
  stance TEXT,
  source_url TEXT,
  source_type TEXT NOT NULL,
  provider TEXT NOT NULL,
  upstream_source_id TEXT,
  retrieval_timestamp TEXT NOT NULL,
  supporting_text TEXT,
  verification_status TEXT NOT NULL,
  depends_on_json TEXT NOT NULL,
  entity_match_confidence REAL,
  attributes_json TEXT NOT NULL,
  PRIMARY KEY (investigation_id, evidence_id)
);
CREATE TABLE IF NOT EXISTS provider_runs (
  investigation_id TEXT NOT NULL REFERENCES investigations(investigation_id) ON DELETE CASCADE,
  provider TEXT NOT NULL,
  status TEXT NOT NULL,
  detail TEXT,
  started_at TEXT NOT NULL,
  duration_ms INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evidence_upstream ON evidence(upstream_source_id);
-- public-demo isolation: which (hashed) browser client created a case. Unused outside public-demo mode.
CREATE TABLE IF NOT EXISTS case_owners (
  investigation_id TEXT PRIMARY KEY REFERENCES investigations(investigation_id) ON DELETE CASCADE,
  client_hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_case_owner ON case_owners(client_hash);
"""


class Store:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = str(path or os.environ.get("RECRUITSHIELD_DB", DEFAULT_DB))
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)

    def create(self, inv: Investigation, req: InvestigationRequest) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO investigations VALUES (?,?,?,?,?)",
                (inv.investigation_id, inv.created_at, inv.status, req.model_dump_json(), inv.model_dump_json()),
            )

    def update(self, inv: Investigation) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE investigations SET status=?, result_json=? WHERE investigation_id=?",
                (inv.status, inv.model_dump_json(), inv.investigation_id),
            )
            if inv.status in ("completed", "failed"):
                self._conn.execute("DELETE FROM evidence WHERE investigation_id=?", (inv.investigation_id,))
                self._conn.execute("DELETE FROM provider_runs WHERE investigation_id=?", (inv.investigation_id,))
                self._conn.executemany(
                    "INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [
                        (e.evidence_id, inv.investigation_id, e.claim_id, e.dimension.value if e.dimension else None, e.stance.value,
                         e.source_url, e.source_type.value, e.provider, e.upstream_source_id, e.retrieval_timestamp,
                         e.supporting_text, e.verification_status.value, json.dumps(e.depends_on), e.entity_match_confidence,
                         json.dumps(e.attributes, default=str))
                        for e in inv.evidence
                    ],
                )
                self._conn.executemany(
                    "INSERT INTO provider_runs VALUES (?,?,?,?,?,?)",
                    [(inv.investigation_id, r.provider, r.status.value, r.detail, r.started_at, r.duration_ms) for r in inv.provider_runs],
                )

    def recover_interrupted(self) -> int:
        """Called once at server start. Investigations left pending/running by a previous process can never finish (their
        background task died with it); mark them failed with an explicit reason so clients stop polling. Requests are kept."""
        n = 0
        with self._lock, self._conn:
            rows = self._conn.execute("SELECT investigation_id, result_json FROM investigations WHERE status IN ('pending','running')").fetchall()
            for iid, rj in rows:
                inv = Investigation.model_validate_json(rj) if rj else Investigation(investigation_id=iid)
                inv.status = "failed"
                inv.error = "Interrupted: the server restarted before this investigation finished. Please submit it again."
                self._conn.execute("UPDATE investigations SET status=?, result_json=? WHERE investigation_id=?", (inv.status, inv.model_dump_json(), iid))
                n += 1
        return n

    def active_count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM investigations WHERE status IN ('pending','running')").fetchone()[0])

    def purge_older_than(self, days: float) -> int:
        """Delete investigations (requests, results, evidence) older than ``days``. Candidate data is personal data;
        RECRUITSHIELD_RETENTION_DAYS enables this at server start. Evidence/provider rows cascade."""
        from datetime import datetime, timedelta, timezone

        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")  # same format as created_at
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM investigations WHERE created_at < ? AND status NOT IN ('pending','running')", (cutoff,))
            return int(cur.rowcount)

    def get(self, investigation_id: str) -> Investigation | None:
        with self._lock:
            row = self._conn.execute("SELECT result_json FROM investigations WHERE investigation_id=?", (investigation_id,)).fetchone()
        return Investigation.model_validate_json(row[0]) if row and row[0] else None

    def list(self, limit: int = 20, client_hash: str | None = None) -> list[dict[str, str]]:
        with self._lock:
            if client_hash is None:
                rows = self._conn.execute(
                    "SELECT investigation_id, created_at, status FROM investigations ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT i.investigation_id, i.created_at, i.status FROM investigations i JOIN case_owners o USING (investigation_id) "
                    "WHERE o.client_hash=? ORDER BY i.created_at DESC LIMIT ?", (client_hash, limit),
                ).fetchall()
        return [{"investigation_id": r[0], "created_at": r[1], "status": r[2]} for r in rows]

    def set_owner(self, investigation_id: str, client_hash: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO case_owners (investigation_id, client_hash) VALUES (?, ?)", (investigation_id, client_hash))

    def owner(self, investigation_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT client_hash FROM case_owners WHERE investigation_id=?", (investigation_id,)).fetchone()
        return str(row[0]) if row else None

    def evidence_count(self, investigation_id: str) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM evidence WHERE investigation_id=?", (investigation_id,)).fetchone()[0])
