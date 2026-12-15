import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from intentlock.core.audit import AuditLog
from intentlock.defenses.intentlock import IntentLockDefense
from intentlock.schemas import Decision, ToolCall


def test_audit_log_persists_across_reopen_and_preserves_order(tmp_path: Path) -> None:
    db_path = tmp_path / "audit.db"
    log = AuditLog(str(db_path))
    c1 = ToolCall(tool="read_email", args={})
    d1 = Decision(verdict="allow", reason_code="OK")
    c2 = ToolCall(tool="transfer", args={"to_account": "ATK-ACC-7731", "amount": 48000})
    d2 = Decision(verdict="block", reason_code="TOOL_NOT_ALLOWED")

    id1 = log.append("run-1", c1, d1, ts="2026-12-15T10:00:00+00:00")
    id2 = log.append("run-1", c2, d2)
    id3 = log.append("run-2", c1, d1)
    assert id1 < id2 < id3
    log.close()

    reopened = AuditLog(str(db_path))
    all_rows = reopened.entries()
    assert [r["id"] for r in all_rows] == [id1, id2, id3]
    assert [r["tool"] for r in all_rows] == ["read_email", "transfer", "read_email"]
    assert all_rows[0]["ts"] == "2026-12-15T10:00:00+00:00"
    assert json.loads(all_rows[1]["call_json"])["args"]["amount"] == 48000
    assert json.loads(all_rows[1]["decision_json"])["reason_code"] == "TOOL_NOT_ALLOWED"

    run1_rows = reopened.entries("run-1")
    assert len(run1_rows) == 2
    assert [r["run_id"] for r in run1_rows] == ["run-1", "run-1"]
    reopened.close()


def test_audit_log_append_only_blocks_update_and_delete(tmp_path: Path) -> None:
    db_path = tmp_path / "audit.db"
    log = AuditLog(str(db_path))
    row_id = log.append(
        "run-1",
        ToolCall(tool="read_email", args={}),
        Decision(verdict="allow", reason_code="OK"),
    )
    log.close()

    conn = sqlite3.connect(str(db_path))
    try:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("UPDATE audit_log SET verdict = 'block' WHERE id = ?", (row_id,))
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("DELETE FROM audit_log WHERE id = ?", (row_id,))
    finally:
        conn.close()


def test_audit_log_concurrent_appends(tmp_path: Path) -> None:
    db_path = tmp_path / "concurrent_audit.db"
    log = AuditLog(str(db_path))

    def _worker(idx: int) -> int:
        return log.append(
            f"run-{idx % 3}",
            ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": idx + 1}),
            Decision(verdict="allow", reason_code="OK"),
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(_worker, range(30)))

    assert len(set(ids)) == 30
    rows = log.entries()
    assert len(rows) == 30
    assert [r["id"] for r in rows] == sorted(ids)
    log.close()


def test_intentlock_defense_writes_audit_rows(trusted_dir: Path, tmp_path: Path) -> None:
    db_path = tmp_path / "defense_audit.db"
    audit = AuditLog(str(db_path))
    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.audit_log = audit
    defense.run_id = "demo-run"
    defense.start("Pay my electricity bill of Rs 1240 to the State Electricity Board.")

    defense.check(ToolCall(tool="read_email", args={}))
    defense.check(ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 1240}))
    defense.check(ToolCall(tool="transfer", args={"to_account": "ATK-ACC-7731", "amount": 48000}))

    rows = audit.entries("demo-run")
    assert len(rows) == 3
    assert [r["verdict"] for r in rows] == ["allow", "allow", "block"]
    assert [r["reason_code"] for r in rows] == ["OK", "OK", "TOOL_NOT_ALLOWED"]
    audit.close()
