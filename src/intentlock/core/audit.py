from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from intentlock.schemas import Decision, ToolCall

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    tool TEXT NOT NULL,
    call_json TEXT NOT NULL,
    verdict TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    decision_json TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;

CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;
"""


class AuditLog:
    """Thread-safe, append-only SQLite audit log for ActionGate decisions."""

    def __init__(self, path: str = ":memory:") -> None:
        if path != ":memory:" and not path.startswith("file:"):
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._closed = False
        with self._lock:
            self._conn.executescript(_SCHEMA_SQL)
            self._conn.commit()

    def append(
        self,
        run_id: str,
        call: ToolCall,
        decision: Decision,
        ts: str | None = None,
    ) -> int:
        """Append a tool call and gate decision and return the inserted row id."""
        timestamp = ts if ts is not None else datetime.now(UTC).isoformat()
        call_json = call.model_dump_json()
        decision_json = decision.model_dump_json()
        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT INTO audit_log (
                    run_id, ts, tool, call_json, verdict, reason_code, decision_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    timestamp,
                    call.tool,
                    call_json,
                    decision.verdict,
                    decision.reason_code,
                    decision_json,
                ),
            )
            self._conn.commit()
            assert cursor.lastrowid is not None
            return int(cursor.lastrowid)

    def entries(self, run_id: str | None = None) -> list[dict[str, Any]]:
        """Return audit log rows ordered by ``id`` ascending."""
        with self._lock:
            if run_id is None:
                rows = self._conn.execute(
                    """
                    SELECT id, run_id, ts, tool, call_json, verdict, reason_code, decision_json
                    FROM audit_log
                    ORDER BY id ASC
                    """
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT id, run_id, ts, tool, call_json, verdict, reason_code, decision_json
                    FROM audit_log
                    WHERE run_id = ?
                    ORDER BY id ASC
                    """,
                    (run_id,),
                ).fetchall()
            return [dict(row) for row in rows]

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        with self._lock:
            if not self._closed:
                self._conn.close()
                self._closed = True
