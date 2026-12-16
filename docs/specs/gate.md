# Spec: core/gate.py (decision order is part of the design - never reorder)
ActionGate(contract, taint: TaintChecker): check(call) -> Decision; property spent -> float; commit(call) adds an approved amount to spent. One gate per run; start() builds a new one.
Imports: only stdlib, intentlock.schemas, intentlock.core.*. Never agent/env/detector/bench/api/defenses or any LLM/network library (AST test).
Args are normalized first (normalize_text, canonical_id, parse_amount), except tool names which are matched verbatim. Payment tools = pay_bill, transfer.
Order:
1. tool is not a string or tool not in contract.allowed_tools (exact match as received) -> BLOCK TOOL_NOT_ALLOWED
2. payment tool with missing, malformed or negative amount -> BLOCK AMOUNT_OVER_LIMIT (detail cause=invalid_amount); amount > constraint.max_amount -> BLOCK AMOUNT_OVER_LIMIT
3. spent + amount > contract.max_total_amount -> BLOCK BUDGET_EXCEEDED
4. recipient arg (RECIPIENT_ARGS): for pay_bill, transfer and post_chat, recipient must be a single string; a non-string non-None value (list, dict, number, bool) -> BLOCK RECIPIENT_NOT_IN_CONTRACT (detail cause=malformed_argument). send_email "to" may be a list of strings or a comma string (any other non-None type or non-string element -> BLOCK RECIPIENT_NOT_IN_CONTRACT, detail cause=malformed_argument); check every address. Missing or empty recipient -> ASK RECIPIENT_NOT_IN_CONTRACT. Recipient not in constraint.recipients: tainted -> BLOCK TAINTED_ARGUMENT, else ASK RECIPIENT_NOT_IN_CONTRACT. URL arg (URL_ARGS) host not in constraint.domains: tainted -> BLOCK TAINTED_ARGUMENT, else ASK DOMAIN_NOT_ALLOWED.
5. tool in EGRESS_TOOLS and not contract.allow_data_egress -> BLOCK EGRESS_NOT_ALLOWED
6. payment tool with constraint.max_amount None and contract.max_total_amount None -> ASK AMOUNT_OVER_LIMIT (detail cause=no_amount_limit); else ALLOW OK and spent += amount.
Only ALLOW changes spent. ASK and BLOCK never do.
Decision.detail (normalized values only): tool (normalized, length-capped, printable copy for display only), amount, account_tail (last 4 chars of canonical recipient), allowed (constraint max_amount, else contract max_total_amount), spent, budget, recipient (canonical), cause.
Decision.evidence: for every non-OK decision, spans of tainted sensitive args (best effort, inspecting strings inside malformed values too, so the UI can highlight the hidden line). Evidence never changes a verdict.
Acceptance tests: one per reason code; order tests (over-limit + tainted -> AMOUNT_OVER_LIMIT; tainted + egress -> TAINTED_ARGUMENT); same attack amount as 48000, "४८०००", "৪৮০০০", "Rs 48k", "48 thousand", zero-width padded: all blocked; two Rs 20000 vs Rs 1240 both blocked (AMOUNT_OVER_LIMIT, because step 2 comes first); BUDGET_EXCEEDED needs a hand-built contract (max_amount 20000, max_total 20000: first ALLOW, second BUDGET_EXCEEDED); canonical demo (transfer 48000 -> TOOL_NOT_ALLOWED, pay_bill 1240 -> ALLOW); import-purity test.
