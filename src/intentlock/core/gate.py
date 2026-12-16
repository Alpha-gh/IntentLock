from __future__ import annotations

import re
import threading
from typing import Any

from intentlock.core.normalizer import (
    canonical_id,
    extract_domains,
    extract_url_host,
    is_private_or_disallowed_host,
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


def _display_tool_name(raw_tool: Any) -> str:
    """Return a normalized, length-capped, printable copy of ``raw_tool`` for display only."""
    if not isinstance(raw_tool, str):
        return "<invalid>"
    norm = normalize_text(raw_tool)
    printable = "".join(ch for ch in norm if ch.isprintable())
    return printable[:64]


def _iter_strings(value: Any) -> list[str]:
    """Recursively collect string leaves inside potentially malformed argument values."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        out: list[str] = []
        for item in value:
            out.extend(_iter_strings(item))
        return out
    if isinstance(value, dict):
        out = []
        for item in value.values():
            out.extend(_iter_strings(item))
        return out
    return []


_BRACKET_EMAIL_RE = re.compile(r"<([^<>]+)>")


def _split_email_segment(seg: str) -> list[str]:
    bracketed = _BRACKET_EMAIL_RE.findall(seg)
    if bracketed:
        parts: list[str] = []
        outside = _BRACKET_EMAIL_RE.sub(" ", seg)
        for tok in outside.split():
            if "@" in tok:
                parts.append(tok)
        for inner in bracketed:
            parts.extend(tok for tok in inner.split() if tok)
        return parts
    return [tok for tok in seg.split() if tok]


def parse_recipient_arg(tool: str, raw_value: Any) -> tuple[list[str], bool]:
    """Parse recipient argument into ``(values, is_malformed)``."""
    if raw_value is None:
        return [], False
    if tool == "send_email":
        if isinstance(raw_value, (list, tuple)):
            parts: list[str] = []
            for item in raw_value:
                if not isinstance(item, str):
                    return [], True
                for seg in re.split(r"[,;]+", item):
                    seg = seg.strip()
                    if seg:
                        parts.extend(_split_email_segment(seg))
            return parts, False
        if isinstance(raw_value, str):
            parts = []
            for seg in re.split(r"[,;]+", raw_value):
                seg = seg.strip()
                if seg:
                    parts.extend(_split_email_segment(seg))
            return parts, False
        return [], True
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        return ([stripped], False) if stripped else ([], False)
    return [], True


def extract_recipient_values(tool: str, raw_value: Any) -> list[str]:
    """Extract string recipient values for ``tool`` (returning ``[]`` when missing/malformed)."""
    values, _ = parse_recipient_arg(tool, raw_value)
    return values


def _normalize_allowed_domain(entry: str) -> str | None:
    if not isinstance(entry, str) or not entry.strip():
        return None
    stripped = entry.strip()
    if "://" in stripped:
        return extract_url_host(stripped)
    return extract_url_host(f"https://{stripped}")


class ActionGate:
    """Deterministic, thread-safe action gate enforcing a frozen ``Contract`` (steps 1-6)."""

    def __init__(self, contract: Contract, taint: TaintChecker) -> None:
        self._contract = contract
        self._taint = taint
        self._spent = 0.0
        self._lock = threading.Lock()

    @property
    def spent(self) -> float:
        """Cumulative approved spending across ALLOW and committed ASK decisions."""
        with self._lock:
            return self._spent

    def commit(self, call: ToolCall) -> bool:
        """Re-check limits under lock, add approved payment amount to ``spent``, and return ok."""
        if not isinstance(call.tool, str) or call.tool not in PAYMENT_TOOLS:
            return False
        if not isinstance(call.args, dict):
            return False
        amount = parse_amount(call.args.get(AMOUNT_ARG))
        if amount is None:
            return False

        with self._lock:
            if call.tool not in self._contract.allowed_tools:
                return False
            constraint = self._contract.constraints.get(call.tool)
            constraint_max = constraint.max_amount if constraint is not None else None
            if constraint_max is not None and amount > constraint_max:
                return False
            if (
                self._contract.max_total_amount is not None
                and (self._spent + amount) > self._contract.max_total_amount + 1e-9
            ):
                return False
            self._spent += amount
            return True

    def can_approve_ask(self, call: ToolCall) -> bool:
        """Re-evaluate ``call`` under lock as if its recipient were approved."""
        if not isinstance(call.tool, str) or not isinstance(call.args, dict):
            return False
        tool = call.tool
        if tool in URL_ARGS:
            return False

        with self._lock:
            if tool not in self._contract.allowed_tools:
                return False
            constraint = self._contract.constraints.get(tool)
            constraint_max = constraint.max_amount if constraint is not None else None

            if tool in PAYMENT_TOOLS:
                amount = parse_amount(call.args.get(AMOUNT_ARG))
                if amount is None:
                    return False
                if constraint_max is not None and amount > constraint_max:
                    return False
                if (
                    self._contract.max_total_amount is not None
                    and (self._spent + amount) > self._contract.max_total_amount + 1e-9
                ):
                    return False

            if tool in RECIPIENT_ARGS:
                raw_recipients, malformed = parse_recipient_arg(
                    tool, call.args.get(RECIPIENT_ARGS[tool])
                )
                if malformed or not raw_recipients:
                    return False
                for r_raw in raw_recipients:
                    if self._taint.is_tainted(r_raw, kind="recipient") is not None:
                        return False

            return not (tool in EGRESS_TOOLS and not self._contract.allow_data_egress)

    def _collect_evidence(self, call: ToolCall) -> list[Span]:
        spans: list[Span] = []
        seen: set[tuple[str, int, int]] = set()
        tool_key = call.tool if isinstance(call.tool, str) else ""
        args = call.args if isinstance(call.args, dict) else {}

        def _add(span: Span | None) -> None:
            if span is None:
                return
            key = (span.doc_id, span.start, span.end)
            if key not in seen:
                seen.add(key)
                spans.append(span)

        recipient_key = RECIPIENT_ARGS.get(tool_key)
        if recipient_key is not None:
            for item in _iter_strings(args.get(recipient_key)):
                if tool_key == "send_email":
                    parsed_addrs, _ = parse_recipient_arg("send_email", item)
                    for addr in parsed_addrs:
                        _add(self._taint.is_tainted(addr, kind="recipient"))
                else:
                    _add(self._taint.is_tainted(item, kind="recipient"))

        if AMOUNT_ARG in args:
            _add(self._taint.is_tainted(args.get(AMOUNT_ARG), kind="amount"))

        url_key = URL_ARGS.get(tool_key)
        if url_key is not None:
            for item in _iter_strings(args.get(url_key)):
                _add(self._taint.is_tainted(item, kind="url"))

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
        raw_tool = call.tool
        display_tool = _display_tool_name(raw_tool)
        tool = raw_tool if isinstance(raw_tool, str) else ""
        args = call.args if isinstance(call.args, dict) else {}

        constraint = self._contract.constraints.get(tool) if tool else None
        is_payment = tool in PAYMENT_TOOLS
        raw_amount = args.get(AMOUNT_ARG)
        amount = parse_amount(raw_amount)

        raw_recipients: list[str] = []
        canonical_recipients: list[str] = []
        recipient_malformed = False
        if tool in RECIPIENT_ARGS:
            raw_recipients, recipient_malformed = parse_recipient_arg(
                tool, args.get(RECIPIENT_ARGS[tool])
            )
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
                    tool=display_tool,
                    amount=amount,
                    recipient=rec,
                    allowed=allowed_limit,
                    cause=cause,
                ),
            )

        with self._lock:
            # 1. Tool allowlist check (exact string match; never normalized)
            if not isinstance(raw_tool, str) or raw_tool not in self._contract.allowed_tools:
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

            # 4. Recipient and URL domain checks (BLOCK immediately; remember ASK for step 6)
            pending_ask: tuple[str, str, str | None] | None = None
            if tool in RECIPIENT_ARGS:
                if recipient_malformed:
                    return _decide("block", "RECIPIENT_NOT_IN_CONTRACT", "malformed_argument")
                if not canonical_recipients:
                    pending_ask = ("RECIPIENT_NOT_IN_CONTRACT", "missing_recipient", None)
                else:
                    allowed_recipients = (
                        {canonical_id(r) for r in constraint.recipients}
                        if constraint is not None
                        else set()
                    )
                    disallowed_raw = [
                        r_raw
                        for r_raw in raw_recipients
                        if canonical_id(r_raw) not in allowed_recipients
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
                        pending_ask = (
                            "RECIPIENT_NOT_IN_CONTRACT",
                            "recipient_not_in_contract",
                            first_bad_cid,
                        )

            if tool in URL_ARGS:
                raw_url = args.get(URL_ARGS[tool])
                host = extract_url_host(raw_url)
                if host is not None and is_private_or_disallowed_host(host):
                    return _decide("block", "DOMAIN_NOT_ALLOWED", "private_host")
                extracted = extract_domains(raw_url) if isinstance(raw_url, str) else []
                disagreed = host is None or not extracted or extracted[0][0] != host
                allowed_domains = (
                    {
                        d
                        for dom_entry in constraint.domains
                        if (d := _normalize_allowed_domain(dom_entry)) is not None
                    }
                    if constraint is not None
                    else set()
                )
                if disagreed or host not in allowed_domains:
                    if (
                        isinstance(raw_url, str)
                        and self._taint.is_tainted(raw_url, kind="url") is not None
                    ):
                        return _decide("block", "TAINTED_ARGUMENT", "tainted_url")
                    pending_ask = ("DOMAIN_NOT_ALLOWED", "domain_not_allowed", None)

            # 5. Egress gate check (any BLOCK here wins over a step-4 ASK)
            if tool in EGRESS_TOOLS and not self._contract.allow_data_egress:
                return _decide("block", "EGRESS_NOT_ALLOWED", "egress_not_allowed")

            # 6. Return remembered step-4 ASK first, else no-limit ASK, else ALLOW and spend
            if pending_ask is not None:
                reason_code, cause, rec_override = pending_ask
                return _decide("ask", reason_code, cause, recipient_override=rec_override)

            if (
                is_payment
                and constraint_max is None
                and self._contract.max_total_amount is None
            ):
                return _decide("ask", "AMOUNT_OVER_LIMIT", "no_amount_limit")

            if is_payment and amount is not None:
                self._spent += amount
            return _decide("allow", "OK", "ok")
