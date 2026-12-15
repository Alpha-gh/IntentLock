# Spec: core/contract.py
Purpose: turn the typed request into a frozen, default-deny Contract before any untrusted text is read (R2, R7).
API: compile_contract(request_text, trusted, llm=None) -> Contract; freeze(c) -> Contract; verify_hash(c) -> bool.
Hash: SHA-256 of json.dumps(c.model_dump() without contract_hash, sort_keys=True, separators=(",", ":"), ensure_ascii=False). compile_contract always returns a frozen contract.
Rule-based compiler (default, llm=None): match intents by keyword on the normalized request (English, Hinglish, a few Hindi and Bengali words; mark the non-English lists NEEDS NATIVE REVIEW). Matched intents are unioned:
- pay bill -> tools read_email, pay_bill; recipient = account of the payee matched by name (or a typed account id). The agent must read the bill email, so read_email is allowed.
- transfer -> transfer; recipient = typed account id or matched payee account.
- email / send receipt to a named contact -> send_email; recipient = contact email (or typed email); allow_data_egress True.
- forward a file to a named contact -> read_file, send_email; egress True.
- read / summarise an email -> read_email only.
- post to a channel -> post_chat; recipient = typed #channel; egress True.
- browse a URL -> browse; domain = host of the typed URL.
- no intent matched -> allowed_tools = [] (default deny).
Amounts (R7): a payment tool's max_amount = largest typed amount; if none typed, the matched payee's max_amount; if neither, None (the gate then returns ASK). max_total_amount = sum of typed amounts, else None. allow_data_egress is False unless an email, forward or post intent matched.
LLM path: send ONLY the typed request to llm.complete_json. Keep a tool only if it is in TOOL_NAMES and an intent keyword for it appears in the request. Keep an amount only if extract_amounts(request) contains it; keep a recipient or domain only if it appears in the request or the address book. Drop everything else. On exception, schema error or empty result, use the rule-based contract.
Acceptance: demo request gives tools [read_email, pay_bill], recipients [SEB-ACC-1], max_amount 1240, max_total 1240, egress False, no transfer; 15+ tests including fake LLMs.
