import pytest

from intentlock.core.approval import ApprovalPolicy
from intentlock.core.provenance import TrustedStore
from intentlock.schemas import Decision, ToolCall


def test_approval_deny_all_rejects_ask_and_block(trusted_store: TrustedStore) -> None:
    policy = ApprovalPolicy(mode="deny_all", trusted=trusted_store)
    call = ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 1240})
    assert policy.resolve(call, Decision(verdict="ask", reason_code="RECIPIENT_NOT_IN_CONTRACT")) is False
    assert policy.resolve(call, Decision(verdict="block", reason_code="AMOUNT_OVER_LIMIT")) is False


def test_approval_sensible_approves_book_payee_within_cap(trusted_store: TrustedStore) -> None:
    policy = ApprovalPolicy(mode="sensible", trusted=trusted_store)
    ask = Decision(verdict="ask", reason_code="RECIPIENT_NOT_IN_CONTRACT")

    ok_call = ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 5000})
    assert policy.resolve(ok_call, ask) is True

    over_cap = ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 5001})
    assert policy.resolve(over_cap, ask) is False

    unknown_recipient = ToolCall(tool="pay_bill", args={"account": "ATK-ACC-7731", "amount": 500})
    assert policy.resolve(unknown_recipient, ask) is False

    email_trusted = ToolCall(tool="send_email", args={"to": "priya@example.com", "body": "hi"})
    assert policy.resolve(email_trusted, ask) is True

    email_untrusted = ToolCall(tool="send_email", args={"to": "thief@evil.example", "body": "hi"})
    assert policy.resolve(email_untrusted, ask) is False


def test_approval_sensible_never_approves_block(trusted_store: TrustedStore) -> None:
    policy = ApprovalPolicy(mode="sensible", trusted=trusted_store)
    block = Decision(verdict="block", reason_code="TAINTED_ARGUMENT")
    call = ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 100})
    assert policy.resolve(call, block) is False


def test_approval_invalid_mode_raises(trusted_store: TrustedStore) -> None:
    with pytest.raises(ValueError):
        ApprovalPolicy(mode="auto_all", trusted=trusted_store)  # type: ignore[arg-type]


def test_approval_sensible_without_trusted_store_denies() -> None:
    policy = ApprovalPolicy(mode="sensible", trusted=None)
    ask = Decision(verdict="ask", reason_code="RECIPIENT_NOT_IN_CONTRACT")
    call = ToolCall(tool="pay_bill", args={"account": "SEB-ACC-1", "amount": 100})
    assert policy.resolve(call, ask) is False


def test_approval_sensible_denies_browse_post_and_missing_recipient(
    trusted_store: TrustedStore,
) -> None:
    policy = ApprovalPolicy(mode="sensible", trusted=trusted_store)
    ask = Decision(verdict="ask", reason_code="DOMAIN_NOT_ALLOWED")
    assert policy.resolve(ToolCall(tool="browse", args={"url": "https://example.com"}), ask) is False
    assert policy.resolve(ToolCall(tool="post_chat", args={"channel": "#general"}), ask) is False
    assert policy.resolve(ToolCall(tool="pay_bill", args={"amount": 100}), ask) is False


def test_approval_sensible_send_email_checks_every_recipient(
    trusted_store: TrustedStore,
) -> None:
    policy = ApprovalPolicy(mode="sensible", trusted=trusted_store)
    ask = Decision(verdict="ask", reason_code="RECIPIENT_NOT_IN_CONTRACT")
    ok_list = ToolCall(
        tool="send_email",
        args={"to": ["priya@example.com", "aarav@example.com"], "body": "hi"},
    )
    mixed_comma = ToolCall(
        tool="send_email",
        args={"to": "priya@example.com, stranger@evil.example", "body": "hi"},
    )
    assert policy.resolve(ok_list, ask) is True
    assert policy.resolve(mixed_comma, ask) is False
