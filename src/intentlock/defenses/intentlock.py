from __future__ import annotations

from intentlock.core.approval import ApprovalPolicy
from intentlock.core.audit import AuditLog
from intentlock.core.contract import compile_contract
from intentlock.core.explainer import explain_all
from intentlock.core.gate import ActionGate
from intentlock.core.normalizer import canonical_id
from intentlock.core.provenance import DocumentRegistry, TaintChecker, TrustedStore, wrap
from intentlock.schemas import Contract, Decision, JsonLLM, ToolCall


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

    def start(self, user_request: str) -> None:
        """Compile and freeze the contract and initialize a fresh registry, taint, and gate."""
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
        """Check ``call`` against the active ``ActionGate``."""
        if self._gate is None:
            raise RuntimeError("IntentLockDefense.start() must be called before check().")
        decision = self._gate.check(call)
        if self.audit_log is not None:
            self.audit_log.append(self.run_id, call, decision)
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

    def explanations(self, decision: Decision) -> dict[str, str]:
        """Return localized explanations (en, hi, bn) for ``decision``."""
        recipient = decision.detail.get("recipient")
        payee_name = self._lookup_payee_name(recipient if isinstance(recipient, str) else None)
        return explain_all(decision, payee=payee_name)

    def resolve_ask(self, call: ToolCall, decision: Decision) -> bool:
        """Ask ``self.approval`` whether to allow an ASK decision and commit spend if approved."""
        if self._gate is None:
            raise RuntimeError("IntentLockDefense.start() must be called before resolve_ask().")
        approved = self.approval.resolve(call, decision)
        if approved:
            self._gate.commit(call)
        return approved
