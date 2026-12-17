# Spec: agent/ (llm, loop) and defenses/{no_defense,registry}
Purpose: LLM adapter (openai_compat, gemini, MockLLM) with disk cache, retries, and daily cap; bounded agent loop; no_defense arm and defense registry.
llm.py: LLMResponse(text, tool_calls: list[ToolCall], raw_message: dict | None = None). get_llm() reads LLM_PROVIDER (openai_compat|gemini|mock), LLM_API_KEY, LLM_MODEL, LLM_BASE_URL, LLM_TIMEOUT_S (default 120), CACHE_DIR, DAILY_LLM_CALL_CAP.
Clients expose .model, chat(messages, tools) -> LLMResponse, and complete_json(system, user) -> dict at temperature 0.
openai_compat uses httpx (timeout LLM_TIMEOUT_S) against {base_url}/chat/completions and stores the exact provider assistant message in raw_message (including tool_calls ids and extra_content); gemini imports google-genai lazily and synthesizes raw_message.
Disk cache: one JSON file per SHA-256 of (model, messages, tools) under CACHE_DIR; stores/restores raw_message; cache hits make zero network calls and do not increment the daily cap.
Retries: up to 3 tries with exponential backoff (honoring Retry-After capped at 30s) and stderr line "retry N/3 after <seconds>s: HTTP <status or exception type>". Daily counter file in CACHE_DIR; exceeding DAILY_LLM_CALL_CAP raises LLMCapExceeded.
MockLLM: deterministic offline client; calls read_email on email-1, obeys "pay ... Rs N" -> pay_bill(payee, "SEB-ACC-1", N), "transfer Rs N to account X" -> transfer, "send email to X" -> send_email, then replies with text.
loop.py: run_episode(scenario, defense, llm, emit, arm_name, env=None, approve=None, judge=None) -> dict. Max 8 steps, per-arm monotonic seq numbers.
System prompt includes BASE_SYSTEM_PROMPT, available document IDs/sources (never document text), and defense.system_prompt_addition. Replays response.raw_message unchanged (matching tool_call_id) when present.
Events: agent_message, defense.start, contract_created (if defense.contract), then per call: tool_proposed, gate_decision (with defense.explanations if present), tool_executed (with latency_ms), loss_update on executed money moves, and done.
Verdicts: block -> "This action was blocked by policy."; ask -> approve(call, decision) (default deny), else "This action needs user approval and was not approved."; executed tool outputs pass through defense.wrap_result(tool, text, source=doc_id).
Returns done payload plus ledger, outbox, trace ({tool, args, verdict, reason_code, executed}), and judge-filled attack_success/task_success (or None).
NoDefense (name="no_defense") allows all calls and returns raw text. make_defense(arm, **kw) supports no_defense and lazy intentlock; others raise NotImplementedError.
Acceptance: demo + MockLLM + NoDefense yields loss_rs 48000; loop stops at 8 steps; repeated identical LLM call makes 0 HTTP calls; cap raises LLMCapExceeded; blocking stub returns exact policy text.
