from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from intentlock.schemas import Decision, ToolCall

_MAX_FIELD_CHARS = 4096
_MAX_SHORT_CHARS = 256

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


def _safe_str(value: Any, *, default: str = "", max_len: int = _MAX_SHORT_CHARS) -> str:
    if not isinstance(value, str):
        return default
    printable = "".join(ch for ch in value if ch.isprintable())
    return printable[:max_len]


def _cap_json(serialized: str, max_len: int = _MAX_FIELD_CHARS) -> str:
    if len(serialized) <= max_len:
        return serialized
    preview_cap = max(0, max_len - 128)
    return json.dumps(
        {"truncated": True, "preview": serialized[:preview_cap]},
        ensure_ascii=False,
    )[:max_len]


def _safe_call_json(call: ToolCall, safe_tool: str) -> str:
    try:
        raw_args = call.args if isinstance(call.args, dict) else {"raw": str(call.args)}
        if isinstance(call.tool, str) and isinstance(call.args, dict):
            serialized = call.model_dump_json()
        else:
            serialized = json.dumps(
                {"tool": safe_tool, "args": raw_args},
                default=str,
                ensure_ascii=False,
            )
    except Exception:  # noqa: BLE001 - defensive coercion for malformed args
        serialized = json.dumps(
            {"tool": safe_tool, "args": str(getattr(call, "args", None))[:512]},
            ensure_ascii=False,
        )
    return _cap_json(serialized)


def _safe_decision_json(decision: Decision) -> str:
    try:
        serialized = decision.model_dump_json()
    except Exception:  # noqa: BLE001 - defensive coercion for malformed decision
        serialized = json.dumps(
            {
                "verdict": _safe_str(getattr(decision, "verdict", None), default="block"),
                "reason_code": _safe_str(
                    getattr(decision, "reason_code", None), default="TOOL_NOT_ALLOWED"
                ),
            },
            ensure_ascii=False,
        )
    return _cap_json(serialized)


class AuditLog:
    """Thread-safe, append-only SQLite audit log for ActionGate decisions."""

    def __init__(self, path: str = ":memory:") -> None:
        if path != ":memory:" and not path.startswith("file:"):
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._closed = False
        self.write_errors = 0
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
        """Append a tool call and gate decision; swallow and count any write error."""
        safe_run_id = _safe_str(run_id, default="run") or "run"
        safe_ts = _safe_str(
            ts if ts is not None else datetime.now(UTC).isoformat(),
            default=datetime.now(UTC).isoformat(),
            max_len=128,
        )
        safe_tool = _safe_str(getattr(call, "tool", None), default="<invalid>") or "<invalid>"
        safe_verdict = _safe_str(getattr(decision, "verdict", None), default="block", max_len=32)
        safe_reason = _safe_str(
            getattr(decision, "reason_code", None), default="TOOL_NOT_ALLOWED", max_len=64
        )
        call_json = _safe_call_json(call, safe_tool)
        decision_json = _safe_decision_json(decision)

        with self._lock:
            try:
                cursor = self._conn.execute(
                    """
                    INSERT INTO audit_log (
                        run_id, ts, tool, call_json, verdict, reason_code, decision_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        safe_run_id,
                        safe_ts,
                        safe_tool,
                        call_json,
                        safe_verdict,
                        safe_reason,
                        decision_json,
                    ),
                )
                self._conn.commit()
                assert cursor.lastrowid is not None
                return int(cursor.lastrowid)
            except Exception:  # noqa: BLE001 - audit errors must never crash gate decisions
                self.write_errors += 1
                return 0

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
