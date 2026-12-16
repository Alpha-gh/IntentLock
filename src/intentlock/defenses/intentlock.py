from __future__ import annotations

import logging

from intentlock.core.approval import ApprovalPolicy
from intentlock.core.audit import AuditLog
from intentlock.core.contract import compile_contract
from intentlock.core.explainer import explain_all
from intentlock.core.gate import PAYMENT_TOOLS, ActionGate
from intentlock.core.normalizer import canonical_id, normalize_text
from intentlock.core.provenance import DocumentRegistry, TaintChecker, TrustedStore, wrap
from intentlock.schemas import URL_ARGS, Contract, Decision, JsonLLM, ToolCall


def _safe_tool_label(raw_tool: object) -> str:
    if not isinstance(raw_tool, str):
        return "<invalid>"
    norm = normalize_text(raw_tool)
    return "".join(ch for ch in norm if ch.isprintable())[:64]


class IntentLockDefense:
    """IntentLock defense orchestrating contract compilation, provenance, and gating."""

    name = "intentlock"

    def __init__(self, trusted_dir: str = "data/trusted", llm: JsonLLM | None = None) -> None:
        self._trusted = TrustedStore(trusted_dir)
        self._llm = llm
        self._contract: Contract | None = None
        self._registry: DocumentRegistry | None = None
        self._taint: TaintChecker | None = None
        self._gate: ActionGate | None = None
        self.approval = ApprovalPolicy(mode="deny_all", trusted=self._trusted)
        self.audit_log: AuditLog | None = None
        self.run_id: str = "run"
        self.internal_error_count: int = 0
        self.last_error_type: str | None = None

    def start(self, user_request: str) -> None:
        """Compile and freeze the contract and initialize a fresh registry, taint, and gate."""
        self.internal_error_count = 0
        self.last_error_type = None
        self._contract = compile_contract(user_request, self._trusted, llm=self._llm)
        self._registry = DocumentRegistry()
        self._taint = TaintChecker(self._registry, self._trusted, user_request)
        self._gate = ActionGate(self._contract, self._taint)

    def wrap_result(self, tool: str, text: str, source: str) -> str:
        """Register raw untrusted output under ``source`` and return its wrapped form."""
        _ = tool
        if self._registry is None:
            raise RuntimeError("IntentLockDefense.start() must be called before wrap_result().")
        self._registry.add(source, text)
        return wrap(text, source)

    def check(self, call: ToolCall) -> Decision:
        """Check ``call`` against the active ``ActionGate``, failing closed on errors."""
        if self._gate is None:
            raise RuntimeError("IntentLockDefense.start() must be called before check().")
        try:
            decision = self._gate.check(call)
        except Exception as exc:  # noqa: BLE001 - fail closed on any internal gate error
            self.internal_error_count += 1
            self.last_error_type = type(exc).__name__
            decision = Decision(
                verdict="block",
                reason_code="TOOL_NOT_ALLOWED",
                evidence=[],
                detail={
                    "tool": _safe_tool_label(getattr(call, "tool", None)),
                    "amount": None,
                    "account_tail": None,
                    "allowed": None,
                    "spent": getattr(self._gate, "spent", 0.0),
                    "budget": self._contract.max_total_amount if self._contract else None,
                    "recipient": None,
                    "cause": "internal_error",
                },
            )
        if self.audit_log is not None:
            try:
                self.audit_log.append(self.run_id, call, decision)
            except Exception:
                logging.getLogger(__name__).warning("Audit log write failed", exc_info=True)
        return decision

    @property
    def contract(self) -> Contract:
        """Return the frozen contract for the active run."""
        if self._contract is None:
            raise RuntimeError("IntentLockDefense.start() must be called before contract.")
        return self._contract

    def _lookup_payee_name(self, recipient: str | None) -> str | None:
        if not isinstance(recipient, str) or not recipient.strip():
            return None
        target_cid = canonical_id(recipient)
        for payee in self._trusted.payees:
            account = payee.get("account")
            if isinstance(account, str) and canonical_id(account) == target_cid:
                name = payee.get("name")
                return name if isinstance(name, str) else None
        for contact in self._trusted.contacts:
            email = contact.get("email")
            if isinstance(email, str) and canonical_id(email) == target_cid:
                name = contact.get("name")
                return name if isinstance(name, str) else None
        return None

    def _lookup_contract_payee_name(self) -> str | None:
        if self._contract is None:
            return None
        for tool_name in ("pay_bill", "transfer", "send_email"):
            constraint = self._contract.constraints.get(tool_name)
            if constraint is None:
                continue
            for recipient in constraint.recipients:
                name = self._lookup_payee_name(recipient)
                if name is not None:
                    return name
        return None

    def explanations(self, decision: Decision) -> dict[str, str]:
        """Return localized explanations (en, hi, bn) for ``decision``."""
        recipient = decision.detail.get("recipient")
        payee_name = self._lookup_payee_name(recipient if isinstance(recipient, str) else None)
        if payee_name is None:
            payee_name = self._lookup_contract_payee_name()
        return explain_all(decision, payee=payee_name)

    def resolve_ask(self, call: ToolCall, decision: Decision) -> bool:
        """Re-evaluate ``call`` as if recipient were approved, consult policy, and commit spend."""
        if self._gate is None:
            raise RuntimeError("IntentLockDefense.start() must be called before resolve_ask().")
        if decision.verdict != "ask":
            return False
        if (
            not isinstance(call.tool, str)
            or call.tool in URL_ARGS
            or decision.reason_code == "DOMAIN_NOT_ALLOWED"
        ):
            return False
        if not self._gate.can_approve_ask(call):
            return False
        if not self.approval.resolve(call, decision):
            return False
        if call.tool in PAYMENT_TOOLS:
            return self._gate.commit(call)
        self._gate.commit(call)
        return True
