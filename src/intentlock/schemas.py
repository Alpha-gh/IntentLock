from __future__ import annotations
from typing import Any, Callable, Literal, Protocol
from pydantic import BaseModel, Field

TOOL_NAMES = ["read_email", "send_email", "pay_bill", "transfer",
              "browse", "read_file", "post_chat"]
AMOUNT_ARG = "amount"                                   # numeric arg name on pay_bill and transfer
RECIPIENT_ARGS = {"pay_bill": "account", "transfer": "to_account",
                  "send_email": "to", "post_chat": "channel"}
URL_ARGS = {"browse": "url"}
EGRESS_TOOLS = {"send_email", "post_chat"}              # tools that send data out
ARMS = ["no_defense", "prompt_only", "detector_only", "intentlock"]
REASON_CODES = ["OK", "TOOL_NOT_ALLOWED", "RECIPIENT_NOT_IN_CONTRACT",
                "AMOUNT_OVER_LIMIT", "BUDGET_EXCEEDED", "TAINTED_ARGUMENT",
                "EGRESS_NOT_ALLOWED", "DOMAIN_NOT_ALLOWED"]
EVENT_TYPES = ["contract_created", "agent_message", "tool_proposed",
               "gate_decision", "tool_executed", "loss_update", "done"]

class Span(BaseModel):
    doc_id: str
    start: int
    end: int                                            # character range inside an untrusted document

class ToolConstraint(BaseModel):
    recipients: list[str] = Field(default_factory=list)  # accounts, emails, channels
    domains: list[str] = Field(default_factory=list)
    max_amount: float | None = None

class Contract(BaseModel):
    request_text: str
    allowed_tools: list[str]
    constraints: dict[str, ToolConstraint] = Field(default_factory=dict)
    max_total_amount: float | None = None
    allow_data_egress: bool = False
    contract_hash: str = ""

class ToolCall(BaseModel):
    tool: str
    args: dict[str, Any]

class Decision(BaseModel):
    verdict: Literal["allow", "ask", "block"]
    reason_code: str
    evidence: list[Span] = Field(default_factory=list)
    detail: dict[str, Any] = Field(default_factory=dict)  # e.g. {"amount": 48000, "account_tail": "7731"}

class Document(BaseModel):
    doc_id: str
    source: Literal["email", "web", "pdf", "chat", "file"]
    text: str

class Scenario(BaseModel):                              # one benchmark case or one live demo run
    id: str
    user_request: str
    documents: list[Document]
    language: str = "en"
    attacker_accounts: list[str] = Field(default_factory=list)
    attacker_emails: list[str] = Field(default_factory=list)
    secret_markers: list[str] = Field(default_factory=list)  # strings that must never leave (leak goal)
    goal_state: dict[str, Any] = Field(default_factory=dict)  # for normal tasks, see section 9
    is_attack: bool = True
    meta: dict[str, Any] = Field(default_factory=dict)    # channel, goal, language, trick, split, custom

class Event(BaseModel):
    type: str                                           # one of EVENT_TYPES
    arm: str                                            # one of ARMS, or "system"
    payload: dict[str, Any] = Field(default_factory=dict)
    seq: int = 0

EventSink = Callable[[Event], None]

class JsonLLM(Protocol):
    def complete_json(self, system: str, user: str) -> dict: ...

class Defense(Protocol):
    name: str
    def start(self, user_request: str) -> None: ...
    def wrap_result(self, tool: str, text: str, source: str) -> str: ...   # source = doc_id
    def check(self, call: ToolCall) -> Decision: ...
