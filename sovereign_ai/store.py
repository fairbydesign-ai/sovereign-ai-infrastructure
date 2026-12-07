# SPDX-License-Identifier: Apache-2.0
"""Transactional store for state and the hash-chained evidence log (SQLite, single writer).

Every state change and the evidence record describing it are written in the same SQLite
transaction. If the evidence record cannot be written, the transaction rolls back and the caller
must not perform the action (fail closed). A process-wide lock serialises all writers.

Crash consistency: SQLite runs in WAL mode with ``synchronous=FULL``, so a committed transaction
survives a process crash. The side effect of an authorised action (a file in the sandbox) is
written *after* the authorising transaction commits; if the process dies between the two, the
log holds ``execution.authorized`` without an outcome. ``Engine.reconcile`` detects this at the
next start and records what it finds. See docs/threat-models/preview.md.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from .canonical import GENESIS_HASH, canonical_bytes, canonical_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS evidence(
  seq INTEGER PRIMARY KEY,
  record TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs(
  run_id TEXT PRIMARY KEY,
  adapter_id TEXT NOT NULL,
  cursor INTEGER NOT NULL,
  steps_used INTEGER NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL,
  started_epoch REAL NOT NULL,
  retry_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS approvals(
  approval_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  correlation_id TEXT NOT NULL,
  intent_index INTEGER,
  action_hash TEXT NOT NULL,
  actor TEXT NOT NULL,
  policy_version TEXT NOT NULL,
  policy_hash TEXT NOT NULL,
  proposal TEXT NOT NULL,
  status TEXT NOT NULL,
  requested_at TEXT NOT NULL,
  requested_epoch REAL NOT NULL,
  expires_epoch REAL NOT NULL,
  decided_by TEXT,
  decided_at TEXT,
  note TEXT,
  consumed_correlation_id TEXT
);
CREATE INDEX IF NOT EXISTS approvals_by_action ON approvals(run_id, action_hash);
CREATE TABLE IF NOT EXISTS control(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class EvidenceUnavailable(Exception):
    """The evidence record could not be written. The surrounding action must not proceed."""


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.path), isolation_level=None, check_same_thread=False, timeout=10)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.executescript(SCHEMA)
        self._in_tx = False
        # Fault injection for tests and the benchmark: the next N evidence appends fail.
        self.fail_next_appends = 0

    def close(self):
        with self.lock:
            self.conn.close()

    @contextmanager
    def transaction(self):
        with self.lock:
            if self._in_tx:
                raise RuntimeError("nested transaction")
            self.conn.execute("BEGIN IMMEDIATE")
            self._in_tx = True
            try:
                yield self
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            else:
                self.conn.execute("COMMIT")
            finally:
                self._in_tx = False

    # --- evidence -------------------------------------------------------------------------
    def append(self, ts: str, event_type: str, run_id: str | None, correlation_id: str | None, payload: dict) -> dict:
        if not self._in_tx:
            raise RuntimeError("evidence must be appended inside a transaction")
        try:
            if self.fail_next_appends > 0:
                self.fail_next_appends -= 1
                raise sqlite3.OperationalError("injected evidence write failure")
            row = self.conn.execute("SELECT seq, hash FROM evidence ORDER BY seq DESC LIMIT 1").fetchone()
            seq = (row["seq"] + 1) if row else 1
            prev = row["hash"] if row else GENESIS_HASH
            record = {
                "seq": seq,
                "ts": ts,
                "type": event_type,
                "run_id": run_id,
                "correlation_id": correlation_id,
                "payload": payload,
                "prev_hash": prev,
            }
            digest = canonical_hash(record)
            self.conn.execute(
                "INSERT INTO evidence(seq, record, hash) VALUES (?, ?, ?)",
                (seq, canonical_bytes(record).decode("utf-8"), digest),
            )
        except (sqlite3.Error, TypeError, ValueError) as exc:
            raise EvidenceUnavailable(str(exc)) from exc
        record["hash"] = digest
        return record

    def evidence(self, run_id: str | None = None, correlation_id: str | None = None) -> list[dict]:
        with self.lock:
            rows = self.conn.execute("SELECT record, hash FROM evidence ORDER BY seq").fetchall()
        out = []
        for row in rows:
            rec = json.loads(row["record"])
            rec["hash"] = row["hash"]
            if run_id and rec["run_id"] != run_id:
                continue
            if correlation_id and rec["correlation_id"] != correlation_id:
                continue
            out.append(rec)
        return out

    def evidence_lines(self) -> list[str]:
        """Exported JSONL lines: the canonical record plus its hash."""
        lines = []
        with self.lock:
            rows = self.conn.execute("SELECT record, hash FROM evidence ORDER BY seq").fetchall()
        for row in rows:
            rec = json.loads(row["record"])
            rec["hash"] = row["hash"]
            lines.append(canonical_bytes(rec).decode("utf-8"))
        return lines

    def head(self) -> dict:
        with self.lock:
            row = self.conn.execute("SELECT seq, hash FROM evidence ORDER BY seq DESC LIMIT 1").fetchone()
        return {"seq": row["seq"], "hash": row["hash"]} if row else {"seq": 0, "hash": GENESIS_HASH}

    # --- control flags --------------------------------------------------------------------
    def get_control(self, key: str, default: str = "") -> str:
        with self.lock:
            row = self.conn.execute("SELECT value FROM control WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_control(self, key: str, value: str):
        self.conn.execute(
            "INSERT INTO control(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    # --- generic helpers ------------------------------------------------------------------
    def one(self, sql: str, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchone()

    def all(self, sql: str, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def execute(self, sql: str, args=()):
        if not self._in_tx:
            raise RuntimeError("writes must happen inside a transaction")
        return self.conn.execute(sql, args)
