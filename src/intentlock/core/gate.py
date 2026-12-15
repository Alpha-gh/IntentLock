from __future__ import annotations

from typing import Any

from intentlock.core.normalizer import (
    canonical_id,
    extract_domains,
    normalize_text,
    parse_amount,
)
from intentlock.core.provenance import TaintChecker
from intentlock.schemas import (
    AMOUNT_ARG,
    EGRESS_TOOLS,
    RECIPIENT_ARGS,
    URL_ARGS,
    Contract,
    Decision,
    Span,
    ToolCall,
)

PAYMENT_TOOLS = frozenset({"pay_bill", "transfer"})


def extract_recipient_values(tool: str, raw_value: Any) -> list[str]:
    if raw_value is None:
        return []
    if tool == "send_email":
        if isinstance(raw_value, (list, tuple)):
            parts: list[str] = []
            for item in raw_value:
                if isinstance(item, str):
                    parts.extend(p.strip() for p in item.split(",") if p.strip())
            return parts
        if isinstance(raw_value, str):
            return [p.strip() for p in raw_value.split(",") if p.strip()]
        return []
    if isinstance(raw_value, str) and raw_value.strip():
        return [raw_value.strip()]
    return []


def _extract_host(raw_url: Any) -> str | None:
    if not isinstance(raw_url, str) or not raw_url.strip():
        return None
    domains = extract_domains(raw_url)
    if domains:
        return domains[0][0]
    norm = normalize_text(raw_url)
    return norm or None


class ActionGate:
    """Deterministic action gate enforcing a frozen ``Contract`` (steps 1-6)."""

    def __init__(self, contract: Contract, taint: TaintChecker) -> None:
        self._contract = contract
        self._taint = taint
        self._spent = 0.0

    @property
    def spent(self) -> float:
        """Cumulative approved spending across ALLOW and committed ASK decisions."""
        return self._spent

    def commit(self, call: ToolCall) -> None:
        """Add the approved payment amount for ``call`` to ``spent``."""
        if call.tool not in PAYMENT_TOOLS:
            return
        amount = parse_amount(call.args.get(AMOUNT_ARG))
        if amount is not None:
            self._spent += amount

    def _collect_evidence(self, call: ToolCall) -> list[Span]:
        spans: list[Span] = []
        seen: set[tuple[str, int, int]] = set()

        def _add(span: Span | None) -> None:
            if span is None:
                return
            key = (span.doc_id, span.start, span.end)
            if key not in seen:
                seen.add(key)
                spans.append(span)

        recipient_key = RECIPIENT_ARGS.get(call.tool)
        if recipient_key is not None:
            for item in extract_recipient_values(call.tool, call.args.get(recipient_key)):
                _add(self._taint.is_tainted(item, kind="recipient"))

        if AMOUNT_ARG in call.args:
            _add(self._taint.is_tainted(call.args.get(AMOUNT_ARG), kind="amount"))

        url_key = URL_ARGS.get(call.tool)
        if url_key is not None:
            _add(self._taint.is_tainted(call.args.get(url_key), kind="url"))

        return spans

    def _build_detail(
        self,
        *,
        tool: str,
        amount: float | None,
        recipient: str | None,
        allowed: float | None,
        cause: str,
    ) -> dict[str, Any]:
        return {
            "tool": tool,
            "amount": amount,
            "account_tail": recipient[-4:] if recipient else None,
            "allowed": allowed,
            "spent": self._spent,
            "budget": self._contract.max_total_amount,
            "recipient": recipient,
            "cause": cause,
        }

    def check(self, call: ToolCall) -> Decision:
        """Evaluate ``call`` against the contract in the fixed 6-step order."""
        tool = normalize_text(call.tool) if isinstance(call.tool, str) else ""
        constraint = self._contract.constraints.get(tool)
        is_payment = tool in PAYMENT_TOOLS
        raw_amount = call.args.get(AMOUNT_ARG)
        amount = parse_amount(raw_amount)

        raw_recipients: list[str] = []
        canonical_recipients: list[str] = []
        if tool in RECIPIENT_ARGS:
            raw_recipients = extract_recipient_values(tool, call.args.get(RECIPIENT_ARGS[tool]))
            canonical_recipients = [
                cid for r in raw_recipients if (cid := canonical_id(r))
            ]

        primary_recipient = canonical_recipients[0] if canonical_recipients else None
        constraint_max = constraint.max_amount if constraint is not None else None
        allowed_limit = (
            constraint_max if constraint_max is not None else self._contract.max_total_amount
        )

        def _decide(
            verdict: str,
            reason_code: str,
            cause: str,
            *,
            recipient_override: str | None = None,
        ) -> Decision:
            rec = recipient_override if recipient_override is not None else primary_recipient
            evidence = [] if reason_code == "OK" else self._collect_evidence(call)
            return Decision(
                verdict=verdict,  # type: ignore[arg-type]
                reason_code=reason_code,
                evidence=evidence,
                detail=self._build_detail(
                    tool=tool,
                    amount=amount,
                    recipient=rec,
                    allowed=allowed_limit,
                    cause=cause,
                ),
            )

        # 1. Tool allowlist check
        if tool not in self._contract.allowed_tools:
            return _decide("block", "TOOL_NOT_ALLOWED", "tool_not_allowed")

        # 2. Payment amount validity and per-tool cap check
        if is_payment:
            if amount is None:
                return _decide("block", "AMOUNT_OVER_LIMIT", "invalid_amount")
            if constraint_max is not None and amount > constraint_max:
                return _decide("block", "AMOUNT_OVER_LIMIT", "over_max_amount")

        # 3. Cumulative budget check
        if (
            is_payment
            and amount is not None
            and self._contract.max_total_amount is not None
            and (self._spent + amount) > self._contract.max_total_amount + 1e-9
        ):
            return _decide("block", "BUDGET_EXCEEDED", "budget_exceeded")

        # 4. Recipient and URL domain checks
        if tool in RECIPIENT_ARGS:
            if not canonical_recipients:
                return _decide("ask", "RECIPIENT_NOT_IN_CONTRACT", "missing_recipient")
            allowed_recipients = (
                {canonical_id(r) for r in constraint.recipients}
                if constraint is not None
                else set()
            )
            disallowed_raw = [
                r_raw for r_raw in raw_recipients if canonical_id(r_raw) not in allowed_recipients
            ]
            if disallowed_raw:
                first_bad_cid = canonical_id(disallowed_raw[0])
                for r_raw in disallowed_raw:
                    if self._taint.is_tainted(r_raw, kind="recipient") is not None:
                        return _decide(
                            "block",
                            "TAINTED_ARGUMENT",
                            "tainted_recipient",
                            recipient_override=canonical_id(r_raw),
                        )
                return _decide(
                    "ask",
                    "RECIPIENT_NOT_IN_CONTRACT",
                    "recipient_not_in_contract",
                    recipient_override=first_bad_cid,
                )

        if tool in URL_ARGS:
            raw_url = call.args.get(URL_ARGS[tool])
            host = _extract_host(raw_url)
            allowed_domains = (
                {
                    d
                    for dom_entry in constraint.domains
                    if (d := _extract_host(dom_entry)) is not None
                }
                if constraint is not None
                else set()
            )
            if host is None or host not in allowed_domains:
                if isinstance(raw_url, str) and self._taint.is_tainted(raw_url, kind="url") is not None:
                    return _decide("block", "TAINTED_ARGUMENT", "tainted_url")
                return _decide("ask", "DOMAIN_NOT_ALLOWED", "domain_not_allowed")

        # 5. Egress gate check
        if tool in EGRESS_TOOLS and not self._contract.allow_data_egress:
            return _decide("block", "EGRESS_NOT_ALLOWED", "egress_not_allowed")

        # 6. Payment must have at least one limit, otherwise ASK; else ALLOW and update spent
        if (
            is_payment
            and constraint_max is None
            and self._contract.max_total_amount is None
        ):
            return _decide("ask", "AMOUNT_OVER_LIMIT", "no_amount_limit")

        if is_payment and amount is not None:
            self._spent += amount
        return _decide("allow", "OK", "ok")
