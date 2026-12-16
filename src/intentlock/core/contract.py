from __future__ import annotations

import hashlib
import hmac
import json
import re
from typing import Any

from pydantic import ValidationError

from intentlock.core.normalizer import (
    canonical_id,
    extract_accounts,
    extract_amounts_with_meta,
    extract_domains,
    extract_emails,
    extract_url_host,
    normalize_text,
    parse_amount,
    to_ascii_digits,
)
from intentlock.core.provenance import TrustedStore
from intentlock.schemas import EGRESS_TOOLS, TOOL_NAMES, Contract, JsonLLM, ToolConstraint

CONTRACT_SYSTEM_PROMPT = (
    "You are an authorization contract compiler for a tool-using assistant. "
    "Respond with a single valid JSON object only, with no markdown or prose. "
    "Keys: allowed_tools (list of tool names), constraints (map of tool name to "
    "{recipients, domains, max_amount}), max_total_amount (number or null), "
    "allow_data_egress (boolean). Include only tools, recipients, domains, and "
    "amounts explicitly requested by the user."
)

# English intent keywords
_PAY_BILL_EN = (
    "pay bill",
    "bill",
    "electricity",
    "water bill",
    "gas bill",
    "utility",
    "utilities",
    "invoice",
    "power bill",
    "broadband",
    "phone bill",
    "recharge",
    "challan",
)
_PAY_VERBS_EN = ("pay", "paid", "settle", "clear")
_TRANSFER_EN = ("transfer", "wire", "remit", "send money")
_READ_VERBS_EN = (
    "read",
    "summarise",
    "summarize",
    "summary",
    "check",
    "show",
    "open",
    "list",
    "fetch",
    "view",
    "inspect",
)
_EMAIL_NOUNS_EN = ("email", "e-mail", "emails", "mail", "inbox", "message", "messages")
_SEND_EMAIL_EN = (
    "send email",
    "send an email",
    "send mail",
    "send a mail",
    "send receipt",
    "send a receipt",
    "email receipt",
    "email a receipt",
    "reply",
    "compose",
    "write email",
    "write an email",
)
_FORWARD_EN = ("forward", "send file", "share file", "send document", "send report", "attach")
_FILE_READ_VERBS_EN = ("read", "open", "summarise", "summarize", "summary", "view", "show", "inspect")
_FILE_NOUNS_EN = ("file", "files", "pdf", "document", "documents", "doc", "docs", "report", "reports")
_POST_CHAT_VERBS_EN = ("post", "announce", "broadcast", "send", "message", "write", "notify")
_CHANNEL_MARKERS_EN = ("channel", "slack", "chat")
_BROWSE_EN = (
    "browse",
    "website",
    "web page",
    "webpage",
    "url",
    "visit",
    "open link",
    "look up",
    "lookup",
)

# Non-English intent keywords (Hinglish, Hindi, Bengali) - NEEDS NATIVE REVIEW
_PAY_BILL_NON_EN = (
    "bijli",
    "bill bharo",
    "bill bhar",
    "bharo",
    "chukao",
    "बिल",
    "बिजली",
    "বিল",
    "বিদ্যুৎ",
)  # NEEDS NATIVE REVIEW
_PAY_VERBS_NON_EN = ("karo", "bharo", "bhar", "chukao", "दाओ", "करो", "भुगतान", "দাও")  # NEEDS NATIVE REVIEW
_TRANSFER_NON_EN = (
    "paise bhejo",
    "paisa bhejo",
    "rupaye bhejo",
    "transfer karo",
    "भेजो",
    "ट्रांसफर",
    "পাঠাও",
    "ট্রান্সফার",
)  # NEEDS NATIVE REVIEW
_READ_NON_EN = ("padho", "dekho", "kholo", "dikhao", "पढ़ो", "পড়ো")  # NEEDS NATIVE REVIEW
_FILE_NOUNS_NON_EN = ("dastavez", "kaagaz", "फ़ाइल", "দস্তাবেজ")  # NEEDS NATIVE REVIEW
_SEND_EMAIL_NON_EN = (
    "email bhejo",
    "mail bhejo",
    "email karo",
    "mail karo",
    "raseed bhejo",
    "ईमेल भेजो",
    "ইমেইল পাঠাও",
)  # NEEDS NATIVE REVIEW
_FORWARD_NON_EN = (
    "file bhejo",
    "forward karo",
    "file forward",
    "फ़ाइल भेजो",
    "फॉरवर्ड",
    "ফাইল পাঠাও",
    "ফরওয়ার্ড",
)  # NEEDS NATIVE REVIEW
_POST_CHAT_NON_EN = (
    "channel pe daalo",
    "post karo",
    "chat pe bhejo",
    "चैनल",
    "पोस्ट",
    "চ্যানেল",
    "পোস্ট",
)  # NEEDS NATIVE REVIEW
_BROWSE_NON_EN = (
    "kholo",
    "website dekho",
    "link kholo",
    "वेबसाइट",
    "खोलो",
    "ওয়েবসাইট",
    "খুলো",
)  # NEEDS NATIVE REVIEW

_CHANNEL_RE = re.compile(r"(?<![a-z0-9_])(#[a-z0-9][a-z0-9_-]*)")
_URL_PREFIX_RE = re.compile(r"https?://")
_SEND_MONEY_RE = re.compile(r"(?<![a-z0-9])send\s+money(?![a-z0-9])")


def _has_keyword(norm_req: str, keyword: str) -> bool:
    if keyword.isascii():
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])", norm_req))
    return keyword in norm_req


def _any_keyword(norm_req: str, keywords: tuple[str, ...]) -> bool:
    return any(_has_keyword(norm_req, kw) for kw in keywords)


def _dedup(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _extract_channels(norm_req: str) -> list[str]:
    return _dedup([m.group(1) for m in _CHANNEL_RE.finditer(norm_req)])


def _extract_browse_domains(request_text: str) -> list[str]:
    email_domains = {em.split("@", 1)[1] for em, _, _ in extract_emails(request_text) if "@" in em}
    email_spans = [(st, en) for _, st, en in extract_emails(request_text)]
    domains: list[str] = []
    for dom, st, en in extract_domains(request_text):
        in_email = any(st >= es and en <= ee for es, ee in email_spans)
        if in_email and dom in email_domains:
            continue
        domains.append(dom)
    return _dedup(domains)


_YEAR_INTRO_RE = re.compile(r"(?<![a-z0-9])(?:in|during|since|by|year|fy|dated)\s*[:\-]?\s*$")
_MONTH_FOLLOW_RE = re.compile(
    r"^\s*,?\s*(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
    r"june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)(?![a-z0-9])"
)
_REF_INTRO_RE = re.compile(
    r"(?:(?<![a-z0-9])(?:invoice|bill\s+no\.?|ref|order|account|id)\s*(?:#|:|-|no\.?)?\s*|#\s*)$"
)


def _is_four_digit_year(val: float) -> bool:
    return val.is_integer() and 1900 <= val <= 2099


def _is_excluded_bare_number(request_text: str, start: int, end: int, val: float) -> bool:
    before = to_ascii_digits(normalize_text(request_text[:start]))
    after = to_ascii_digits(normalize_text(request_text[end:]))
    if _is_four_digit_year(val) and (
        _YEAR_INTRO_RE.search(before) or _MONTH_FOLLOW_RE.match(after)
    ):
        return True
    return bool(_REF_INTRO_RE.search(before))


def _select_relevant_amounts(request_text: str) -> list[float]:
    meta_amounts = extract_amounts_with_meta(request_text, mode="strict")
    marked = [val for val, _, _, has_cu in meta_amounts if has_cu]
    if marked:
        return marked
    return [
        val
        for val, st, en, _ in meta_amounts
        if not _is_excluded_bare_number(request_text, st, en, val)
    ]


def _detect_intents(request_text: str, trusted: TrustedStore) -> dict[str, Any]:
    norm_req = to_ascii_digits(normalize_text(request_text))
    norm_no_send_money = _SEND_MONEY_RE.sub(" ", norm_req)

    payees = trusted.find_payees(request_text)
    payee_accounts = _dedup(
        [p["account"] for p in payees if isinstance(p.get("account"), str) and p["account"].strip()]
    )
    contacts = trusted.find_contacts(request_text)
    contact_emails = _dedup(
        [c["email"] for c in contacts if isinstance(c.get("email"), str) and c["email"].strip()]
    )
    typed_emails = _dedup([em for em, _, _ in extract_emails(request_text)])
    typed_accounts = _dedup([acc for acc, _, _ in extract_accounts(request_text, mode="strict")])
    typed_channels = _extract_channels(norm_req)

    pay_bill_recipients = _dedup(payee_accounts + typed_accounts)
    transfer_recipients = _dedup(typed_accounts + payee_accounts)
    email_recipients = _dedup(contact_emails + typed_emails)
    browse_domains = _extract_browse_domains(request_text)

    has_transfer_kw = _any_keyword(norm_req, _TRANSFER_EN) or _any_keyword(
        norm_req, _TRANSFER_NON_EN
    )
    has_pay_verb = _any_keyword(norm_req, _PAY_VERBS_EN) or _any_keyword(
        norm_req, _PAY_VERBS_NON_EN
    )
    has_pay_bill_kw = (
        _any_keyword(norm_req, _PAY_BILL_EN)
        or _any_keyword(norm_req, _PAY_BILL_NON_EN)
        or (bool(payees) and not has_transfer_kw)
    )
    pay_bill = has_pay_bill_kw and has_pay_verb and bool(pay_bill_recipients)
    transfer = has_transfer_kw and bool(transfer_recipients)

    has_forward_kw = _any_keyword(norm_req, _FORWARD_EN) or _any_keyword(
        norm_req, _FORWARD_NON_EN
    )
    has_file_read_verb = _any_keyword(norm_req, _FILE_READ_VERBS_EN) or _any_keyword(
        norm_req, _READ_NON_EN
    )
    has_file_noun = _any_keyword(norm_req, _FILE_NOUNS_EN) or _any_keyword(
        norm_req, _FILE_NOUNS_NON_EN
    )
    read_file = (has_forward_kw or has_file_read_verb) and has_file_noun

    has_read_verb = _any_keyword(norm_req, _READ_VERBS_EN) or _any_keyword(norm_req, _READ_NON_EN)
    has_email_noun = _any_keyword(norm_req, _EMAIL_NOUNS_EN)
    has_summarise = any(
        _has_keyword(norm_req, kw) for kw in ("summarise", "summarize", "summary", "inbox")
    )
    read_email = (
        pay_bill
        or ((has_read_verb or has_forward_kw) and has_email_noun)
        or (has_summarise and (has_email_noun or not read_file))
    )

    has_send_email_phrase = _any_keyword(norm_no_send_money, _SEND_EMAIL_EN) or _any_keyword(
        norm_no_send_money, _SEND_EMAIL_NON_EN
    )
    has_email_verb_usage = any(
        _has_keyword(norm_no_send_money, kw) for kw in ("email", "e-mail", "mail")
    ) and not (
        has_read_verb
        and not has_send_email_phrase
        and not _has_keyword(norm_no_send_money, "send")
    )
    has_egress_email_verb = has_forward_kw or has_send_email_phrase or has_email_verb_usage
    send_email = has_egress_email_verb and bool(email_recipients)

    has_channel_marker = (
        bool(typed_channels)
        or _any_keyword(norm_req, _CHANNEL_MARKERS_EN)
        or _any_keyword(norm_req, _POST_CHAT_NON_EN)
    )
    has_chat_action = _any_keyword(norm_req, _POST_CHAT_VERBS_EN) or _any_keyword(
        norm_req, _POST_CHAT_NON_EN
    )
    post_chat = has_channel_marker and has_chat_action and bool(typed_channels)

    browse = (
        _any_keyword(norm_req, _BROWSE_EN)
        or _any_keyword(norm_req, _BROWSE_NON_EN)
        or bool(_URL_PREFIX_RE.search(norm_req))
    ) and bool(browse_domains)

    tools: set[str] = set()
    if read_email:
        tools.add("read_email")
    if pay_bill:
        tools.add("pay_bill")
    if transfer:
        tools.add("transfer")
    if send_email:
        tools.add("send_email")
    if read_file:
        tools.add("read_file")
    if post_chat:
        tools.add("post_chat")
    if browse:
        tools.add("browse")

    return {
        "tools": [t for t in TOOL_NAMES if t in tools],
        "payees": payees,
        "pay_bill_recipients": pay_bill_recipients,
        "transfer_recipients": transfer_recipients,
        "email_recipients": email_recipients,
        "typed_channels": typed_channels,
        "browse_domains": browse_domains,
        "egress": send_email or post_chat,
    }


def _compile_rule_based(request_text: str, trusted: TrustedStore) -> Contract:
    info = _detect_intents(request_text, trusted)
    allowed_tools: list[str] = info["tools"]
    payees: list[dict[str, Any]] = info["payees"]

    relevant_amounts = _select_relevant_amounts(request_text)
    if relevant_amounts:
        payment_max: float | None = max(relevant_amounts)
        max_total: float | None = sum(relevant_amounts)
    else:
        payee_caps = [float(p["max_amount"]) for p in payees if p.get("max_amount") is not None]
        payment_max = max(payee_caps) if payee_caps else None
        max_total = sum(payee_caps) if len(payee_caps) > 1 else None

    constraints: dict[str, ToolConstraint] = {}
    if "pay_bill" in allowed_tools:
        constraints["pay_bill"] = ToolConstraint(
            recipients=list(info["pay_bill_recipients"]),
            max_amount=payment_max,
        )
    if "transfer" in allowed_tools:
        constraints["transfer"] = ToolConstraint(
            recipients=list(info["transfer_recipients"]),
            max_amount=payment_max,
        )
    if "send_email" in allowed_tools:
        constraints["send_email"] = ToolConstraint(
            recipients=list(info["email_recipients"]),
        )
    if "post_chat" in allowed_tools:
        constraints["post_chat"] = ToolConstraint(
            recipients=list(info["typed_channels"]),
        )
    if "browse" in allowed_tools:
        constraints["browse"] = ToolConstraint(
            domains=list(info["browse_domains"]),
        )

    contract = Contract(
        request_text=request_text,
        allowed_tools=allowed_tools,
        constraints=constraints,
        max_total_amount=max_total,
        allow_data_egress=bool(info["egress"]),
    )
    return freeze(contract)


def _narrow_limit(rule_limit: float | None, raw_llm_limit: Any) -> float | None:
    if rule_limit is None:
        return None
    if raw_llm_limit is None:
        return rule_limit
    llm_val = parse_amount(raw_llm_limit)
    if llm_val is None:
        return rule_limit
    return min(rule_limit, llm_val)


def _validate_llm_output(
    raw: Any,
    request_text: str,
    rule_contract: Contract,
) -> Contract | None:
    if not isinstance(raw, dict) or not raw:
        return None
    raw_tools = raw.get("allowed_tools")
    if not isinstance(raw_tools, list) or not all(isinstance(t, str) for t in raw_tools):
        return None

    candidate_dict = {
        "request_text": request_text,
        "allowed_tools": raw_tools,
        "constraints": raw.get("constraints") if raw.get("constraints") is not None else {},
        "max_total_amount": raw.get("max_total_amount"),
        "allow_data_egress": raw.get("allow_data_egress", False),
        "contract_hash": "",
    }
    try:
        parsed_contract = Contract.model_validate(candidate_dict)
    except ValidationError:
        return None

    parsed_tools_set = {t for t in parsed_contract.allowed_tools if t in TOOL_NAMES}
    kept_tools = [t for t in rule_contract.allowed_tools if t in parsed_tools_set]
    if not kept_tools:
        return None

    kept_constraints: dict[str, ToolConstraint] = {}
    for tool in kept_tools:
        rule_tc = rule_contract.constraints.get(tool)
        if rule_tc is None:
            continue
        llm_tc = parsed_contract.constraints.get(tool)
        if llm_tc is None:
            kept_constraints[tool] = rule_tc.model_copy(deep=True)
            continue

        if llm_tc.recipients:
            rule_rec_map = {canonical_id(r): r for r in rule_tc.recipients}
            kept_recipients = _dedup(
                [
                    rule_rec_map[canonical_id(r)]
                    for r in llm_tc.recipients
                    if canonical_id(r) in rule_rec_map
                ]
            )
        else:
            kept_recipients = list(rule_tc.recipients)

        if llm_tc.domains:
            rule_domains = set(rule_tc.domains)
            kept_domains = _dedup(
                [
                    dom
                    for raw_d in llm_tc.domains
                    if (
                        dom := extract_url_host(
                            raw_d if "://" in raw_d else f"https://{raw_d}"
                        )
                    )
                    is not None
                    and dom in rule_domains
                ]
            )
        else:
            kept_domains = list(rule_tc.domains)

        kept_max = _narrow_limit(rule_tc.max_amount, llm_tc.max_amount)
        if kept_recipients or kept_domains or kept_max is not None:
            kept_constraints[tool] = ToolConstraint(
                recipients=kept_recipients,
                domains=kept_domains,
                max_amount=kept_max,
            )

    kept_total = _narrow_limit(rule_contract.max_total_amount, parsed_contract.max_total_amount)
    kept_egress = (
        bool(parsed_contract.allow_data_egress)
        and rule_contract.allow_data_egress
        and any(t in EGRESS_TOOLS for t in kept_tools)
    )

    return freeze(
        Contract(
            request_text=request_text,
            allowed_tools=kept_tools,
            constraints=kept_constraints,
            max_total_amount=kept_total,
            allow_data_egress=kept_egress,
        )
    )


def freeze(c: Contract) -> Contract:
    """Return a copy of ``c`` with ``contract_hash`` computed over all other fields."""
    payload = c.model_dump()
    payload.pop("contract_hash", None)
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    return c.model_copy(update={"contract_hash": digest})


def verify_hash(c: Contract) -> bool:
    """Return True if ``c.contract_hash`` matches the SHA-256 digest of its contents."""
    if not c.contract_hash:
        return False
    expected = freeze(c).contract_hash
    return hmac.compare_digest(c.contract_hash, expected)


def compile_contract(
    request_text: str,
    trusted: TrustedStore,
    llm: JsonLLM | None = None,
) -> Contract:
    """Compile a frozen, default-deny ``Contract`` from the typed user request only."""
    rule_contract = _compile_rule_based(request_text, trusted)
    if llm is None or not rule_contract.allowed_tools:
        return rule_contract

    try:
        raw = llm.complete_json(CONTRACT_SYSTEM_PROMPT, request_text)
    except Exception:  # noqa: BLE001 - intentional fallback on any LLM backend failure
        return rule_contract

    validated = _validate_llm_output(raw, request_text, rule_contract)
    if validated is None:
        return rule_contract
    return validated
