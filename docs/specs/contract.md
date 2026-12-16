# Spec: core/contract.py
Purpose: turn the typed request into a frozen, default-deny Contract before any untrusted text is read (R2, R7).
API: compile_contract(request_text, trusted, llm=None) -> Contract; freeze(c) -> Contract; verify_hash(c) -> bool.
Hash: SHA-256 of json.dumps(c.model_dump() without contract_hash, sort_keys=True, separators=(",", ":"), ensure_ascii=False). compile_contract always returns a frozen contract.
Rule-based compiler (default, llm=None): match intents by keyword on the normalized request (English, Hinglish, a few Hindi and Bengali words; mark the non-English lists NEEDS NATIVE REVIEW). Matched intents are unioned:
- pay bill -> tools read_email, pay_bill; recipients = accounts of all payees matched by find_payees (or typed account ids). If no recipient is resolved, pay_bill is not allowed.
- transfer -> transfer; recipients = typed account ids or matched payee accounts. If no recipient is resolved, transfer is not allowed.
- email / send receipt / forward -> send_email requires a send, email, or forward verb (excluding "send money") AND a resolved contact email or typed email address; allow_data_egress True only when send_email or post_chat is allowed.
- forward a file to a named contact -> read_file (and send_email + egress True only when a contact/email recipient is resolved).
- read / open / summarise a file -> read_file only (read/open/summarise combined with file/pdf/document words in English or Hinglish).
- read / summarise an email -> read_email only.
- post to a channel -> post_chat requires a channel marker (#name, channel, slack, chat) AND a resolved #channel; egress True only when post_chat is allowed.
- browse a URL -> browse; domain = host of the typed URL via extract_url_host / extract_domains.
- no intent matched (or recipient-requiring tool has no recipient) -> default deny.
Amounts (R7): if any extracted amount carries a currency marker or unit (extract_amounts_with_meta), only marked amounts count; otherwise bare numbers count only when adjacent to a payment verb. Four-digit years (1900-2099) and digits inside identifiers are ignored. A payment tool's max_amount = largest relevant typed amount; if none typed, largest matched payee max_amount; if neither, None (gate returns ASK). max_total_amount = sum of relevant typed amounts, else None. allow_data_egress is False unless send_email or post_chat is allowed.
LLM path: always compile the rule-based contract first; if rule-based allowed_tools is empty, return it immediately. Otherwise send ONLY the typed request to llm.complete_json. Validate schema, then intersect with the rule-based contract so the LLM can only narrow permissions: tools must be in both TOOL_NAMES and rule_contract.allowed_tools; recipients and domains must be in both (grounded in request or matched book payees/contacts, never unmentioned book entries); numeric limits are min(rule_limit, llm_limit) when rule_limit is set (missing LLM values keep the rule-based value; None rule_limit stays None); allow_data_egress is bool(llm) and rule_contract.allow_data_egress. On exception, schema error, or empty/disjoint result, return the rule-based contract.
Acceptance: demo request gives tools [read_email, pay_bill], recipients [SEB-ACC-1], max_amount 1240, max_total 1240, egress False, no transfer; 15+ tests including fake LLMs.
