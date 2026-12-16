from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
from typing import Any

from pydantic import ValidationError

from intentlock.core.normalizer import (
    canonical_id,
    extract_accounts,
    extract_amounts,
    extract_domains,
    extract_emails,
    extract_url_host,
    normalize_text,
    parse_amount,
    to_ascii_digits,
)
from intentlock.core.provenance import TrustedStore
from intentlock.schemas import TOOL_NAMES, Contract, JsonLLM, ToolConstraint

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
_PAY_VERBS_EN = ("pay", "settle", "clear")
_TRANSFER_EN = ("transfer", "wire", "remit", "send money")
_READ_VERBS_EN = ("read", "summarise", "summarize", "summary", "check", "show", "open", "list", "fetch")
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
_READ_FILE_EN = ("read file", "open file", "read the file", "read document", "read report")
_POST_CHAT_EN = ("post", "slack", "chat", "channel", "announce", "broadcast")
_BROWSE_EN = ("browse", "website", "web page", "webpage", "url", "visit", "open link", "look up", "lookup")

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
_PAY_VERBS_NON_EN = ("karo", "bharo", "दाओ", "करो", "भुगतान", "দাও")  # NEEDS NATIVE REVIEW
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
_READ_NON_EN = ("padho", "dekho", "पढ़ो", "পড়ো")  # NEEDS NATIVE REVIEW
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


def _detect_intents(request_text: str, trusted: TrustedStore) -> dict[str, Any]:
    norm_req = to_ascii_digits(normalize_text(request_text))
    payee = trusted.find_payee(request_text)
    contacts = trusted.find_contacts(request_text)
    typed_emails = [em for em, _, _ in extract_emails(request_text)]
    typed_accounts = [acc for acc, _, _ in extract_accounts(request_text)]
    typed_channels = _extract_channels(norm_req)

    has_transfer_kw = _any_keyword(norm_req, _TRANSFER_EN) or _any_keyword(
        norm_req, _TRANSFER_NON_EN
    )
    has_pay_verb = _any_keyword(norm_req, _PAY_VERBS_EN) or _any_keyword(
        norm_req, _PAY_VERBS_NON_EN
    )
    pay_bill = (
        _any_keyword(norm_req, _PAY_BILL_EN)
        or _any_keyword(norm_req, _PAY_BILL_NON_EN)
        or (payee is not None and has_pay_verb and not has_transfer_kw)
    )
    transfer = has_transfer_kw
    forward = _any_keyword(norm_req, _FORWARD_EN) or _any_keyword(norm_req, _FORWARD_NON_EN)
    read_file = forward or _any_keyword(norm_req, _READ_FILE_EN)

    has_read_verb = _any_keyword(norm_req, _READ_VERBS_EN) or _any_keyword(norm_req, _READ_NON_EN)
    has_email_noun = _any_keyword(norm_req, _EMAIL_NOUNS_EN)
    has_summarise = any(
        _has_keyword(norm_req, kw) for kw in ("summarise", "summarize", "summary", "inbox")
    )
    read_email = pay_bill or has_summarise or (has_read_verb and has_email_noun)

    has_send_email_phrase = _any_keyword(norm_req, _SEND_EMAIL_EN) or _any_keyword(
        norm_req, _SEND_EMAIL_NON_EN
    )
    has_email_verb_usage = (
        any(_has_keyword(norm_req, kw) for kw in ("email", "e-mail", "mail"))
        and not (has_read_verb and not has_send_email_phrase and not _has_keyword(norm_req, "send"))
    )
    send_email = forward or has_send_email_phrase or has_email_verb_usage

    post_chat = _any_keyword(norm_req, _POST_CHAT_EN) or _any_keyword(
        norm_req, _POST_CHAT_NON_EN
    )
    if typed_channels and _any_keyword(norm_req, ("send", "message", "write", "notify")):
        post_chat = True

    browse = (
        _any_keyword(norm_req, _BROWSE_EN)
        or _any_keyword(norm_req, _BROWSE_NON_EN)
        or bool(_URL_PREFIX_RE.search(norm_req))
    )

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
        "payee": payee,
        "contacts": contacts,
        "typed_emails": typed_emails,
        "typed_accounts": typed_accounts,
        "typed_channels": typed_channels,
        "browse_domains": _extract_browse_domains(request_text),
        "egress": send_email or post_chat,
    }


def _compile_rule_based(request_text: str, trusted: TrustedStore) -> Contract:
    info = _detect_intents(request_text, trusted)
    allowed_tools: list[str] = info["tools"]
    payee: dict[str, Any] | None = info["payee"]
    typed_accounts: list[str] = info["typed_accounts"]
    contacts: list[dict[str, Any]] = info["contacts"]
    typed_emails: list[str] = info["typed_emails"]
    typed_channels: list[str] = info["typed_channels"]
    browse_domains: list[str] = info["browse_domains"]

    typed_amounts = [amt for amt, _, _ in extract_amounts(request_text)]
    if typed_amounts:
        payment_max: float | None = max(typed_amounts)
        max_total: float | None = sum(typed_amounts)
    else:
        raw_cap = payee.get("max_amount") if payee else None
        payment_max = float(raw_cap) if raw_cap is not None else None
        max_total = None

    constraints: dict[str, ToolConstraint] = {}
    if "pay_bill" in allowed_tools:
        recipients = [payee["account"]] if payee and payee.get("account") else typed_accounts
        constraints["pay_bill"] = ToolConstraint(
            recipients=_dedup(list(recipients)),
            max_amount=payment_max,
        )
    if "transfer" in allowed_tools:
        recipients = list(typed_accounts)
        if not recipients and payee and payee.get("account"):
            recipients = [payee["account"]]
        constraints["transfer"] = ToolConstraint(
            recipients=_dedup(recipients),
            max_amount=payment_max,
        )
    if "send_email" in allowed_tools:
        contact_emails = [c["email"] for c in contacts if isinstance(c.get("email"), str)]
        constraints["send_email"] = ToolConstraint(
            recipients=_dedup(contact_emails + typed_emails),
        )
    if "post_chat" in allowed_tools:
        constraints["post_chat"] = ToolConstraint(
            recipients=typed_channels,
        )
    if "browse" in allowed_tools:
        constraints["browse"] = ToolConstraint(
            domains=browse_domains,
        )

    contract = Contract(
        request_text=request_text,
        allowed_tools=allowed_tools,
        constraints=constraints,
        max_total_amount=max_total,
        allow_data_egress=bool(info["egress"]),
    )
    return freeze(contract)


def _ground_amount(raw_val: Any, typed_amounts: list[float]) -> float | None:
    parsed = parse_amount(raw_val)
    if parsed is None:
        return None
    if any(math.isclose(parsed, amt, rel_tol=1e-9, abs_tol=1e-6) for amt in typed_amounts):
        return parsed
    return None


def _validate_llm_output(
    raw: Any,
    request_text: str,
    trusted: TrustedStore,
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

    allowed_keyword_tools = set(rule_contract.allowed_tools)
    kept_tools = _dedup(
        [t for t in parsed_contract.allowed_tools if t in TOOL_NAMES and t in allowed_keyword_tools]
    )
    if not kept_tools:
        return None

    norm_req = to_ascii_digits(normalize_text(request_text))
    req_recipient_cids = {
        canonical_id(acc) for acc, _, _ in extract_accounts(request_text)
    } | {
        canonical_id(em) for em, _, _ in extract_emails(request_text)
    } | {
        canonical_id(ch) for ch in _extract_channels(norm_req)
    }
    req_domains = {dom for dom, _, _ in extract_domains(request_text)}
    typed_amounts = [amt for amt, _, _ in extract_amounts(request_text)]

    kept_constraints: dict[str, ToolConstraint] = {}
    for tool in kept_tools:
        tc = parsed_contract.constraints.get(tool)
        if tc is None:
            continue
        kept_recipients = _dedup(
            [
                r
                for r in tc.recipients
                if trusted.contains(r) or canonical_id(r) in req_recipient_cids
            ]
        )
        kept_domains = _dedup(
            [
                dom
                for raw_d in tc.domains
                for dom in (
                    [extract_url_host(raw_d)]
                    if "://" in raw_d
                    else [extract_url_host(f"https://{raw_d}")]
                )
                if dom is not None and dom in req_domains
            ]
        )
        kept_max = _ground_amount(tc.max_amount, typed_amounts)
        if kept_recipients or kept_domains or kept_max is not None:
            kept_constraints[tool] = ToolConstraint(
                recipients=kept_recipients,
                domains=kept_domains,
                max_amount=kept_max,
            )

    kept_total = _ground_amount(parsed_contract.max_total_amount, typed_amounts)
    kept_egress = bool(parsed_contract.allow_data_egress) and rule_contract.allow_data_egress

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
    if llm is None:
        return rule_contract

    try:
        raw = llm.complete_json(CONTRACT_SYSTEM_PROMPT, request_text)
    except Exception:  # noqa: BLE001 - intentional fallback on any LLM backend failure
        return rule_contract

    validated = _validate_llm_output(raw, request_text, trusted, rule_contract)
    if validated is None:
        return rule_contract
    return validated
