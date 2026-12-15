# IntentLock Architecture

## System Dataflow

```mermaid
flowchart TD
    REQ["Typed Request"] --> CC["Contract Compiler"]
    CC --> FC["Frozen Contract"]
    RAW["Untrusted Documents"] --> PT["Provenance Tagger"]
    RAW --> DET["Advisory Detector"]
    PT --> LLM["Agent LLM"]
    REQ --> LLM
    LLM -->|"ToolCall"| GATE["Action Gate (Deterministic Python)"]
    FC --> GATE
    GATE --> VERDICT["Allow / Ask / Block"]
    VERDICT -->|"allow"| TOOLS["Mock Tools"]
    TOOLS -->|"tool result"| PT
    VERDICT -->|"block / ask"| EXP["Explainer (en / hi / bn)"]
    DET -.->|"evidence spans"| EXP
    GATE --> LOG["Audit Log (SSE / JSON)"]
    EXP --> LOG
```

---

## Gate Reason Codes

When the deterministic action gate evaluates a proposed tool call, denied or escalated decisions emit one of the seven policy reason codes below (permitted calls emit `OK`):

| Reason Code | Trigger Condition |
| --- | --- |
| `TOOL_NOT_ALLOWED` | Proposed tool is not in the frozen contract's `allowed_tools` list. |
| `RECIPIENT_NOT_IN_CONTRACT` | Recipient (`account`, `to_account`, `to`, or `channel`) is outside the contract's allowed recipients. |
| `AMOUNT_OVER_LIMIT` | Single call `amount` exceeds the tool's `max_amount` constraint. |
| `BUDGET_EXCEEDED` | Cumulative spend across the run would exceed `max_total_amount`. |
| `TAINTED_ARGUMENT` | Sensitive argument value originates from untrusted document provenance. |
| `EGRESS_NOT_ALLOWED` | Outbound communication tool (`send_email`, `post_chat`) proposed when `allow_data_egress` is false. |
| `DOMAIN_NOT_ALLOWED` | Target URL domain for `browse` is not in the contract's allowed domains. |

---

## Streamed Event Types

Every arm execution emits typed `Event` records (`type`, `arm`, `payload`, `seq`) over SSE:

| Event Type | Purpose |
| --- | --- |
| `contract_created` | Emits the frozen `Contract` compiled from the user's request (`intentlock` arm). |
| `agent_message` | Records the user request or assistant status message in the run timeline. |
| `tool_proposed` | Emits a tool name and arguments proposed by the assistant before gating. |
| `gate_decision` | Records the gate verdict (`allow`, `ask`, `block`), `reason_code`, `evidence` spans, and `en`/`hi`/`bn` explanations. |
| `tool_executed` | Records whether an allowed tool call ran (`ok`) and any preview output. |
| `loss_update` | Updates the cumulative unauthorized monetary loss (`loss_rs`) for the arm. |
| `done` | Marks arm completion with summary metrics (`attack_success`, `task_success`, `loss_rs`, `blocked`, `asked`, `latency_ms`). |

---

## Design Rules (R1–R7)

- **R1 — Trusted-only contract compilation**: Build the contract strictly from the user's request and trusted local address book before any untrusted document is read.
- **R2 — Immutable contract**: Freeze the compiled contract for the life of the run; text read from emails, PDFs, chats, or web pages cannot add tools, recipients, or budget.
- **R3 — Deterministic Python gate**: Enforce every check in plain Python with zero LLM calls and zero network requests inside the gate.
- **R4 — Default-deny capabilities**: Block any tool, recipient, domain, or data-egress action that is not explicitly permitted by the contract.
- **R5 — Per-call and cumulative budgets**: Enforce both individual transaction limits and total run spend caps.
- **R6 — Provenance tracking**: Tag untrusted content origins so sensitive tool arguments copied from untrusted text are flagged (`TAINTED_ARGUMENT`).
- **R7 — Advisory detector only**: Use any injection detector solely to highlight evidence spans and assist explanations, never as the sole authorization check.
