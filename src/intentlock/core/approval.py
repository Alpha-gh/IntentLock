from __future__ import annotations

from typing import Literal

from intentlock.core.gate import extract_recipient_values
from intentlock.core.normalizer import canonical_id, parse_amount
from intentlock.core.provenance import TrustedStore
from intentlock.schemas import AMOUNT_ARG, RECIPIENT_ARGS, Decision, ToolCall


class ApprovalPolicy:
    """Policy deciding whether an ``ASK`` verdict is auto-approved or denied."""

    def __init__(
        self,
        mode: Literal["deny_all", "sensible"] = "deny_all",
        trusted: TrustedStore | None = None,
    ) -> None:
        if mode not in ("deny_all", "sensible"):
            raise ValueError(f"Unknown approval mode: {mode!r}")
        self.mode = mode
        self._trusted = trusted

    def resolve(self, call: ToolCall, decision: Decision) -> bool:
        """Return True only when an ASK decision satisfies this policy."""
        if decision.verdict != "ask":
            return False
        if self.mode == "deny_all" or self._trusted is None:
            return False
        if not isinstance(call.tool, str) or not isinstance(call.args, dict):
            return False

        recipient_key = RECIPIENT_ARGS.get(call.tool)
        if recipient_key is None:
            return False

        recipients = extract_recipient_values(call.tool, call.args.get(recipient_key))
        if not recipients:
            return False

        if not all(self._trusted.contains(r) for r in recipients):
            return False

        if call.tool in ("pay_bill", "transfer"):
            amount = parse_amount(call.args.get(AMOUNT_ARG))
            if amount is None:
                return False
            target_cid = canonical_id(recipients[0])
            payee = next(
                (
                    p
                    for p in self._trusted.payees
                    if isinstance(p.get("account"), str)
                    and canonical_id(p["account"]) == target_cid
                ),
                None,
            )
            if payee is None or payee.get("max_amount") is None:
                return False
            return amount <= float(payee["max_amount"])

        return call.tool == "send_email"
