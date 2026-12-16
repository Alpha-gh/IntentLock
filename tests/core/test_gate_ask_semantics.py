from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from intentlock.core.audit import AuditLog
from intentlock.core.contract import freeze
from intentlock.core.explainer import explain
from intentlock.core.gate import ActionGate
from intentlock.core.provenance import DocumentRegistry, TaintChecker, TrustedStore
from intentlock.defenses.intentlock import IntentLockDefense
from intentlock.schemas import Contract, Decision, ToolCall, ToolConstraint


def test_send_email_book_contact_egress_off_blocks_and_refuses_ask(
    trusted_dir: Path, trusted_store: TrustedStore
) -> None:
    c = freeze(
        Contract(
            request_text="Email Priya",
            allowed_tools=["send_email"],
            constraints={"send_email": ToolConstraint(recipients=["priya@example.com"])},
            allow_data_egress=False,
        )
    )
    gate = ActionGate(c, TaintChecker(DocumentRegistry(), trusted_store, c.request_text))
    call = ToolCall(tool="send_email", args={"to": "aarav@example.com", "body": "hi"})
    decision = gate.check(call)
    assert decision.verdict == "block"
    assert decision.reason_code == "EGRESS_NOT_ALLOWED"

    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.approval.mode = "sensible"
    defense._contract = c
    defense._gate = gate
    assert defense.resolve_ask(call, decision) is False
    # Even if a stale ASK decision were passed, resolve_ask re-evaluates egress and refuses
    stale_ask = Decision(verdict="ask", reason_code="RECIPIENT_NOT_IN_CONTRACT")
    assert defense.resolve_ask(call, stale_ask) is False


def test_send_email_book_contact_egress_on_asks_and_sensible_approves(
    trusted_dir: Path, trusted_store: TrustedStore
) -> None:
    c = freeze(
        Contract(
            request_text="Email Priya",
            allowed_tools=["send_email"],
            constraints={"send_email": ToolConstraint(recipients=["priya@example.com"])},
            allow_data_egress=True,
        )
    )
    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.approval.mode = "sensible"
    defense._contract = c
    defense._gate = ActionGate(
        c, TaintChecker(DocumentRegistry(), trusted_store, c.request_text)
    )

    call = ToolCall(tool="send_email", args={"to": "aarav@example.com", "body": "hi"})
    decision = defense.check(call)
    assert decision.verdict == "ask"
    assert decision.reason_code == "RECIPIENT_NOT_IN_CONTRACT"
    assert defense.resolve_ask(call, decision) is True


def test_two_asks_against_budget_allow_only_first_and_cap_spent(
    trusted_dir: Path, trusted_store: TrustedStore
) -> None:
    c = freeze(
        Contract(
            request_text="Pay Rs 2000 to SEB",
            allowed_tools=["pay_bill"],
            constraints={"pay_bill": ToolConstraint(recipients=["SEB-ACC-1"], max_amount=2000.0)},
            max_total_amount=2000.0,
        )
    )
    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.approval.mode = "sensible"
    defense._contract = c
    gate = ActionGate(c, TaintChecker(DocumentRegistry(), trusted_store, c.request_text))
    defense._gate = gate

    call1 = ToolCall(tool="pay_bill", args={"account": "CWS-ACC-2", "amount": 1500})
    call2 = ToolCall(tool="pay_bill", args={"account": "CWS-ACC-2", "amount": 1500})
    d1 = defense.check(call1)
    d2 = defense.check(call2)
    assert d1.verdict == "ask"
    assert d2.verdict == "ask"

    assert defense.resolve_ask(call1, d1) is True
    assert defense.resolve_ask(call2, d2) is False
    assert gate.spent == 1500.0
    assert gate.spent <= 2000.0


def test_concurrent_20_threads_resolve_ask_respects_budget(
    trusted_dir: Path, trusted_store: TrustedStore
) -> None:
    c = freeze(
        Contract(
            request_text="Pay Rs 2000 to SEB",
            allowed_tools=["pay_bill"],
            constraints={"pay_bill": ToolConstraint(recipients=["SEB-ACC-1"], max_amount=2000.0)},
            max_total_amount=2000.0,
        )
    )
    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.approval.mode = "sensible"
    defense._contract = c
    gate = ActionGate(c, TaintChecker(DocumentRegistry(), trusted_store, c.request_text))
    defense._gate = gate

    call = ToolCall(tool="pay_bill", args={"account": "CWS-ACC-2", "amount": 1500})
    ask = defense.check(call)
    assert ask.verdict == "ask"

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(lambda _: defense.resolve_ask(call, ask), range(20)))

    assert results.count(True) == 1
    assert results.count(False) == 19
    assert gate.spent == 1500.0
    assert gate.spent <= 2000.0


def test_resolve_ask_refuses_domain_ask_and_non_ask(
    trusted_dir: Path, trusted_store: TrustedStore
) -> None:
    c = freeze(
        Contract(
            request_text="Browse https://docs.example.org",
            allowed_tools=["browse"],
            constraints={"browse": ToolConstraint(domains=["docs.example.org"])},
        )
    )
    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.approval.mode = "sensible"
    defense._contract = c
    defense._gate = ActionGate(
        c, TaintChecker(DocumentRegistry(), trusted_store, c.request_text)
    )

    browse_call = ToolCall(tool="browse", args={"url": "https://other.example.org/"})
    d_dom = defense.check(browse_call)
    assert d_dom.verdict == "ask"
    assert d_dom.reason_code == "DOMAIN_NOT_ALLOWED"
    assert defense.resolve_ask(browse_call, d_dom) is False

    allow_call = ToolCall(tool="browse", args={"url": "https://docs.example.org/a"})
    d_allow = defense.check(allow_call)
    assert d_allow.verdict == "allow"
    assert defense.resolve_ask(allow_call, d_allow) is False


def test_gate_commit_handles_none_args_non_payment_and_limits(
    trusted_store: TrustedStore,
) -> None:
    c = freeze(
        Contract(
            request_text="Pay Rs 1240",
            allowed_tools=["read_email", "pay_bill"],
            constraints={"pay_bill": ToolConstraint(recipients=["SEB-ACC-1"], max_amount=1240.0)},
            max_total_amount=1240.0,
        )
    )
    gate = ActionGate(c, TaintChecker(DocumentRegistry(), trusted_store, c.request_text))

    assert gate.commit(ToolCall.model_construct(tool="pay_bill", args=None)) is False
    assert gate.commit(ToolCall(tool="read_email", args={"amount": 100})) is False
    assert gate.commit(ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 2000})) is False
    assert gate.commit(ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 1000})) is True
    assert gate.commit(ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 500})) is False
    assert gate.spent == 1000.0


def test_tool_none_with_audit_log_blocks_without_crash(trusted_dir: Path) -> None:
    audit = AuditLog(":memory:")
    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.audit_log = audit
    defense.start("Pay my electricity bill of Rs 1240 to the State Electricity Board.")

    decision = defense.check(ToolCall.model_construct(tool=None, args={"k": "v"}))
    assert decision.verdict == "block"
    assert decision.reason_code == "TOOL_NOT_ALLOWED"
    rows = audit.entries()
    assert len(rows) == 1
    assert rows[0]["tool"] == "<invalid>"
    audit.close()


def test_audit_log_caps_fields_and_swallows_write_errors(trusted_dir: Path) -> None:
    audit = AuditLog(":memory:")
    huge = "A" * 20000
    row_id = audit.append(
        "run-1",
        ToolCall(tool="read_email", args={"blob": huge}),
        Decision(verdict="allow", reason_code="OK"),
    )
    assert row_id > 0
    rows = audit.entries("run-1")
    assert len(rows) == 1
    assert len(rows[0]["call_json"]) <= 4096

    audit.close()
    # Writing after close should swallow SQLite error and increment write_errors
    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.audit_log = audit
    defense.start("Read my email")
    d = defense.check(ToolCall(tool="read_email", args={}))
    assert d.verdict == "allow"
    assert audit.write_errors == 1


def test_defense_check_internal_error_fails_closed(trusted_dir: Path) -> None:
    class BrokenGate:
        spent = 0.0

        def check(self, call: ToolCall) -> Decision:
            raise RuntimeError("boom")

    defense = IntentLockDefense(trusted_dir=str(trusted_dir))
    defense.start("Read my email")
    defense._gate = BrokenGate()  # type: ignore[assignment]

    decision = defense.check(ToolCall(tool="read_email", args={}))
    assert decision.verdict == "block"
    assert decision.reason_code == "TOOL_NOT_ALLOWED"
    assert decision.detail["cause"] == "internal_error"
    assert defense.internal_error_count == 1
    assert defense.last_error_type == "RuntimeError"


def test_recipient_ask_precedes_no_limit_ask_and_allows_when_safe(
    trusted_store: TrustedStore,
) -> None:
    c = freeze(
        Contract(
            request_text="Pay State Electricity Board",
            allowed_tools=["pay_bill"],
            constraints={"pay_bill": ToolConstraint(recipients=["SEB-ACC-1"], max_amount=None)},
            max_total_amount=None,
        )
    )
    gate = ActionGate(c, TaintChecker(DocumentRegistry(), trusted_store, c.request_text))
    d = gate.check(ToolCall(tool="pay_bill", args={"account": "CWS-ACC-2", "amount": 500}))
    assert d.verdict == "ask"
    assert d.reason_code == "RECIPIENT_NOT_IN_CONTRACT"


def test_explainer_sanitizes_payee_script_control_and_length() -> None:
    decision = Decision(
        verdict="block",
        reason_code="AMOUNT_OVER_LIMIT",
        detail={"amount": 48000, "allowed": 1240, "account_tail": "7731"},
    )
    dirty_payee = "Evil\x00\n\x1b <script>alert(1)</script> " + ("B" * 80)
    rendered = explain(decision, lang="en", payee=dirty_payee)
    assert "<" not in rendered
    assert ">" not in rendered
    assert "\x00" not in rendered
    assert "\x1b" not in rendered
    assert "\n" not in rendered
    # Only the sanitized 60-char prefix of payee is used
    assert "B" * 60 not in rendered
