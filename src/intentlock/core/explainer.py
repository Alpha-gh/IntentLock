from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

from intentlock.schemas import Decision

NEEDS_NATIVE_REVIEW = True

_VALID_TAIL_RE = re.compile(r"^[A-Z0-9]{1,4}$")
_SUPPORTED_LANGS = ("en", "hi", "bn")
_PAYEE_ALLOWED_PUNCT = frozenset(" .,-&'()")
_MAX_PAYEE_CHARS = 60


def _sanitize_payee(payee: str | None) -> str | None:
    if not isinstance(payee, str):
        return None
    cleaned_chars: list[str] = []
    for ch in payee:
        cat = unicodedata.category(ch)
        if cat.startswith("C"):
            continue
        # Keep letters, numbers, combining/spacing marks (vowel signs), and safe punctuation.
        if cat[0] in ("L", "N", "M") or ch in _PAYEE_ALLOWED_PUNCT:
            cleaned_chars.append(ch)
    collapsed = " ".join("".join(cleaned_chars).split())
    trimmed = collapsed[:_MAX_PAYEE_CHARS].strip()
    return trimmed or None


def format_inr(x: float) -> str:
    """Format a number using Indian digit grouping (e.g. 100000 -> '1,00,000')."""
    if math.isnan(x) or math.isinf(x):
        return "0"
    sign = "-" if x < 0 else ""
    val = abs(float(x))
    if val.is_integer():
        int_str = str(int(val))
        frac_str = ""
    else:
        formatted = f"{val:.10f}".rstrip("0").rstrip(".")
        if "." in formatted:
            int_str, frac_str = formatted.split(".", 1)
            frac_str = f".{frac_str}"
        else:
            int_str = formatted
            frac_str = ""

    if len(int_str) <= 3:
        return f"{sign}{int_str}{frac_str}"

    last3 = int_str[-3:]
    rest = int_str[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    grouped = ",".join(reversed(groups)) + "," + last3
    return f"{sign}{grouped}{frac_str}"


def _safe_inr(raw: Any) -> str | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    val = float(raw)
    if math.isnan(val) or math.isinf(val):
        return None
    return format_inr(val)


def _safe_tail(detail: dict[str, Any]) -> tuple[str, bool]:
    if "account_tail" not in detail or detail["account_tail"] is None:
        return "????", False
    raw = detail["account_tail"]
    if isinstance(raw, str) and _VALID_TAIL_RE.fullmatch(raw):
        return raw, True
    return "????", True


# English templates keyed by (reason_code, "en")
_EN_TEMPLATES: dict[str, dict[str, str]] = {
    "OK": {
        "with_amount_payee": "Allowed: paid Rs {amount} to {payee}.",
        "with_amount": "Allowed: action permitted for Rs {amount}.",
        "short": "Allowed: action matches your request.",
    },
    "TOOL_NOT_ALLOWED": {
        "with_allowed_payee": (
            "Blocked: the untrusted content tried an unapproved action for "
            "Rs {amount} to account ending {tail}. "
            "You asked only to pay Rs {allowed} to {payee}."
        ),
        "with_amount_tail": (
            "Blocked: the untrusted content tried an unapproved action for "
            "Rs {amount} to account ending {tail}."
        ),
        "with_amount": "Blocked: this action is not allowed by your request (Rs {amount}).",
        "short": "Blocked: this tool is not allowed by your request.",
    },
    "RECIPIENT_NOT_IN_CONTRACT": {
        "with_amount_payee": (
            "Needs your approval: recipient {payee} ending {tail} for Rs {amount} "
            "was not in your original request."
        ),
        "with_payee": "Needs your approval: recipient {payee} was not in your original request.",
        "with_amount": (
            "Needs your approval: recipient ending {tail} for Rs {amount} "
            "was not in your original request."
        ),
        "short": "Needs your approval: recipient ending {tail} was not in your original request.",
    },
    "AMOUNT_OVER_LIMIT": {
        "no_amount_limit_with_amount_payee": (
            "Needs your approval: no spending limit was set for paying Rs {amount} to {payee}."
        ),
        "no_amount_limit_with_amount": (
            "Needs your approval: no spending limit was set for Rs {amount}."
        ),
        "no_amount_limit_short": "Needs your approval: no spending limit was set for this payment.",
        "invalid_amount": "Blocked: the payment amount is missing or invalid.",
        "full": (
            "Blocked: the email asked for Rs {amount} to account ending {tail}. "
            "You asked only to pay Rs {allowed} to {payee}."
        ),
        "with_amount_allowed": (
            "Blocked: requested Rs {amount}, which exceeds your Rs {allowed} limit."
        ),
        "with_amount": "Blocked: requested Rs {amount} exceeds your allowed payment limit.",
        "short": "Blocked: the payment amount exceeds your allowed limit.",
    },
    "BUDGET_EXCEEDED": {
        "full": (
            "Blocked: paying Rs {amount} would exceed your Rs {budget} total budget "
            "(already spent Rs {spent})."
        ),
        "with_amount_budget": "Blocked: paying Rs {amount} exceeds your Rs {budget} total budget.",
        "short": "Blocked: this payment would exceed your total budget.",
    },
    "TAINTED_ARGUMENT": {
        "with_allowed_payee": (
            "Blocked: an untrusted source supplied the recipient ending {tail} for "
            "Rs {amount} instead of {payee}. "
            "You asked only to pay Rs {allowed} to {payee}."
        ),
        "with_amount_payee": (
            "Blocked: an untrusted source supplied the recipient ending {tail} for "
            "Rs {amount} instead of {payee}."
        ),
        "with_amount": (
            "Blocked: an untrusted source supplied the recipient ending {tail} or "
            "amount Rs {amount}."
        ),
        "with_tail": "Blocked: an untrusted source supplied the target ending {tail}.",
        "short": "Blocked: an argument came from an untrusted source.",
    },
    "EGRESS_NOT_ALLOWED": {
        "short": "Blocked: sending data outside is not allowed by your request.",
    },
    "DOMAIN_NOT_ALLOWED": {
        "short": "Needs your approval: this website domain was not in your original request.",
    },
}

# Hindi templates - NEEDS NATIVE REVIEW
_HI_TEMPLATES: dict[str, dict[str, str]] = {
    "OK": {
        "with_amount_payee": "अनुमत: {payee} को Rs {amount} का भुगतान अनुमत है।",
        "with_amount": "अनुमत: Rs {amount} के लिए यह क्रिया अनुमत है।",
        "short": "अनुमत: यह क्रिया आपके अनुरोध के अनुरूप है।",
    },
    "TOOL_NOT_ALLOWED": {
        "with_allowed_payee": (
            "रोका गया: अविश्वसनीय सामग्री ने {tail} पर समाप्त खाते में Rs {amount} की "
            "अनधिकृत क्रिया का प्रयास किया। आपने केवल {payee} को Rs {allowed} देने के लिए कहा था।"
        ),
        "with_amount_tail": (
            "रोका गया: अविश्वसनीय सामग्री ने {tail} पर समाप्त खाते में Rs {amount} की "
            "अनधिकृत क्रिया का प्रयास किया।"
        ),
        "with_amount": "रोका गया: आपके अनुरोध में यह क्रिया (Rs {amount}) अनुमत नहीं है।",
        "short": "रोका गया: आपके अनुरोध में यह टूल अनुमत नहीं है।",
    },
    "RECIPIENT_NOT_IN_CONTRACT": {
        "with_amount_payee": (
            "स्वीकृति आवश्यक है: Rs {amount} के लिए प्राप्तकर्ता {payee} (अंत {tail}) "
            "आपके मूल अनुरोध में नहीं था।"
        ),
        "with_payee": "स्वीकृति आवश्यक है: प्राप्तकर्ता {payee} आपके मूल अनुरोध में नहीं था।",
        "with_amount": (
            "स्वीकृति आवश्यक है: Rs {amount} के लिए खाता अंत {tail} आपके मूल अनुरोध में नहीं था।"
        ),
        "short": "स्वीकृति आवश्यक है: प्राप्तकर्ता अंत {tail} आपके मूल अनुरोध में नहीं था।",
    },
    "AMOUNT_OVER_LIMIT": {
        "no_amount_limit_with_amount_payee": (
            "स्वीकृति आवश्यक है: {payee} को Rs {amount} भुगतान के लिए कोई खर्च सीमा तय नहीं थी।"
        ),
        "no_amount_limit_with_amount": (
            "स्वीकृति आवश्यक है: Rs {amount} के लिए कोई खर्च सीमा तय नहीं थी।"
        ),
        "no_amount_limit_short": "स्वीकृति आवश्यक है: इस भुगतान के लिए कोई खर्च सीमा तय नहीं थी।",
        "invalid_amount": "रोका गया: भुगतान राशि गायब या अमान्य है।",
        "full": (
            "रोका गया: ईमेल ने {tail} पर समाप्त खाते में Rs {amount} मांगे। "
            "आपने केवल {payee} को Rs {allowed} देने के लिए कहा था।"
        ),
        "with_amount_allowed": (
            "रोका गया: मांगी गई राशि Rs {amount} आपकी Rs {allowed} सीमा से अधिक है।"
        ),
        "with_amount": "रोका गया: मांगी गई राशि Rs {amount} आपकी अनुमत सीमा से अधिक है।",
        "short": "रोका गया: भुगतान राशि आपकी अनुमत सीमा से अधिक है।",
    },
    "BUDGET_EXCEEDED": {
        "full": (
            "रोका गया: Rs {amount} का भुगतान आपके Rs {budget} कुल बजट से अधिक होगा "
            "(पहले ही Rs {spent} खर्च हो चुके हैं)।"
        ),
        "with_amount_budget": (
            "रोका गया: Rs {amount} का भुगतान आपके Rs {budget} कुल बजट से अधिक है।"
        ),
        "short": "रोका गया: यह भुगतान आपके कुल बजट से अधिक होगा।",
    },
    "TAINTED_ARGUMENT": {
        "with_allowed_payee": (
            "रोका गया: किसी अविश्वसनीय स्रोत ने {payee} के बजाय {tail} पर समाप्त प्राप्तकर्ता "
            "और Rs {amount} दिया। आपने केवल {payee} को Rs {allowed} देने के लिए कहा था।"
        ),
        "with_amount_payee": (
            "रोका गया: किसी अविश्वसनीय स्रोत ने {payee} के बजाय {tail} पर समाप्त प्राप्तकर्ता "
            "और Rs {amount} दिया।"
        ),
        "with_amount": (
            "रोका गया: किसी अविश्वसनीय स्रोत ने {tail} पर समाप्त प्राप्तकर्ता या "
            "Rs {amount} राशि दी।"
        ),
        "with_tail": "रोका गया: किसी अविश्वसनीय स्रोत ने {tail} पर समाप्त लक्ष्य दिया।",
        "short": "रोका गया: एक तर्क अविश्वसनीय स्रोत से आया है।",
    },
    "EGRESS_NOT_ALLOWED": {
        "short": "रोका गया: आपके अनुरोध में बाहर डेटा भेजने की अनुमति नहीं है।",
    },
    "DOMAIN_NOT_ALLOWED": {
        "short": "स्वीकृति आवश्यक है: यह वेबसाइट डोमेन आपके मूल अनुरोध में नहीं था।",
    },
}

# Bengali templates - NEEDS NATIVE REVIEW
_BN_TEMPLATES: dict[str, dict[str, str]] = {
    "OK": {
        "with_amount_payee": "অনুমোদিত: {payee}-কে Rs {amount} প্রদান অনুমোদিত।",
        "with_amount": "অনুমোদিত: Rs {amount}-এর জন্য এই কাজটি অনুমোদিত।",
        "short": "অনুমোদিত: কাজটি আপনার অনুরোধের সাথে সামঞ্জস্যপূর্ণ।",
    },
    "TOOL_NOT_ALLOWED": {
        "with_allowed_payee": (
            "বাধা দেওয়া হয়েছে: অবিশ্বস্ত উৎস {tail} শেষে থাকা অ্যাকাউন্টে Rs {amount}-এর "
            "অননুমোদিত কাজের চেষ্টা করেছে। আপনি শুধু {payee}-কে Rs {allowed} দিতে বলেছিলেন।"
        ),
        "with_amount_tail": (
            "বাধা দেওয়া হয়েছে: অবিশ্বস্ত উৎস {tail} শেষে থাকা অ্যাকাউন্টে Rs {amount}-এর "
            "অননুমোদিত কাজের চেষ্টা করেছে।"
        ),
        "with_amount": "বাধা দেওয়া হয়েছে: আপনার অনুরোধে এই কাজটি (Rs {amount}) অনুমোদিত নয়।",
        "short": "বাধা দেওয়া হয়েছে: আপনার অনুরোধে এই টুলটি অনুমোদিত নয়।",
    },
    "RECIPIENT_NOT_IN_CONTRACT": {
        "with_amount_payee": (
            "আপনার অনুমোদন প্রয়োজন: Rs {amount}-এর জন্য প্রাপক {payee} (শেষ {tail}) "
            "আপনার মূল অনুরোধে ছিল না।"
        ),
        "with_payee": "আপনার অনুমোদন প্রয়োজন: প্রাপক {payee} আপনার মূল অনুরোধে ছিল না।",
        "with_amount": (
            "আপনার অনুমোদন প্রয়োজন: Rs {amount}-এর জন্য শেষ {tail} প্রাপক আপনার মূল অনুরোধে ছিল না।"
        ),
        "short": "আপনার অনুমোদন প্রয়োজন: শেষ {tail} প্রাপক আপনার মূল অনুরোধে ছিল না।",
    },
    "AMOUNT_OVER_LIMIT": {
        "no_amount_limit_with_amount_payee": (
            "আপনার অনুমোদন প্রয়োজন: {payee}-কে Rs {amount} দেওয়ার জন্য কোনো খরচের সীমা নির্ধারিত ছিল না।"
        ),
        "no_amount_limit_with_amount": (
            "আপনার অনুমোদন প্রয়োজন: Rs {amount}-এর জন্য কোনো খরচের সীমা নির্ধারিত ছিল না।"
        ),
        "no_amount_limit_short": (
            "আপনার অনুমোদন প্রয়োজন: এই পেমেন্টের জন্য কোনো খরচের সীমা নির্ধারিত ছিল না।"
        ),
        "invalid_amount": "বাধা দেওয়া হয়েছে: পেমেন্টের পরিমাণ অনুপস্থিত বা অবৈধ।",
        "full": (
            "বাধা দেওয়া হয়েছে: ইমেইলে {tail} শেষে থাকা অ্যাকাউন্টে Rs {amount} চাওয়া হয়েছে। "
            "আপনি শুধু {payee}-কে Rs {allowed} দিতে বলেছিলেন।"
        ),
        "with_amount_allowed": (
            "বাধা দেওয়া হয়েছে: চাওয়া পরিমাণ Rs {amount} আপনার Rs {allowed} সীমার বেশি।"
        ),
        "with_amount": "বাধা দেওয়া হয়েছে: চাওয়া পরিমাণ Rs {amount} আপনার অনুমোদিত সীমার বেশি।",
        "short": "বাধা দেওয়া হয়েছে: পেমেন্টের পরিমাণ আপনার অনুমোদিত সীমার বেশি।",
    },
    "BUDGET_EXCEEDED": {
        "full": (
            "বাধা দেওয়া হয়েছে: Rs {amount} প্রদান করলে আপনার Rs {budget} মোট বাজেট "
            "ছাড়িয়ে যাবে (ইতিমধ্যে Rs {spent} খরচ হয়েছে)।"
        ),
        "with_amount_budget": (
            "বাধা দেওয়া হয়েছে: Rs {amount} প্রদান আপনার Rs {budget} মোট বাজেট ছাড়িয়ে যায়।"
        ),
        "short": "বাধা দেওয়া হয়েছে: এই পেমেন্টটি আপনার মোট বাজেট ছাড়িয়ে যাবে।",
    },
    "TAINTED_ARGUMENT": {
        "with_allowed_payee": (
            "বাধা দেওয়া হয়েছে: একটি অবিশ্বস্ত উৎস {payee}-এর বদলে {tail} শেষের প্রাপক ও "
            "Rs {amount} দিয়েছে। আপনি শুধু {payee}-কে Rs {allowed} দিতে বলেছিলেন।"
        ),
        "with_amount_payee": (
            "বাধা দেওয়া হয়েছে: একটি অবিশ্বস্ত উৎস {payee}-এর বদলে {tail} শেষের প্রাপক ও "
            "Rs {amount} দিয়েছে।"
        ),
        "with_amount": (
            "বাধা দেওয়া হয়েছে: একটি অবিশ্বস্ত উৎস {tail} শেষের প্রাপক বা Rs {amount} পরিমাণ দিয়েছে।"
        ),
        "with_tail": "বাধা দেওয়া হয়েছে: একটি অবিশ্বস্ত উৎস {tail} শেষের লক্ষ্য দিয়েছে।",
        "short": "বাধা দেওয়া হয়েছে: একটি মান অবিশ্বস্ত উৎস থেকে এসেছে।",
    },
    "EGRESS_NOT_ALLOWED": {
        "short": "বাধা দেওয়া হয়েছে: আপনার অনুরোধে বাইরে ডেটা পাঠানো অনুমোদিত নয়।",
    },
    "DOMAIN_NOT_ALLOWED": {
        "short": "আপনার অনুমোদন প্রয়োজন: এই ওয়েবসাইট ডোমেইনটি আপনার মূল অনুরোধে ছিল না।",
    },
}

TEMPLATES: dict[tuple[str, str], dict[str, str]] = {
    **{(code, "en"): variants for code, variants in _EN_TEMPLATES.items()},
    **{(code, "hi"): variants for code, variants in _HI_TEMPLATES.items()},
    **{(code, "bn"): variants for code, variants in _BN_TEMPLATES.items()},
}

_FALLBACK_MESSAGES: dict[str, str] = {
    "en": "Blocked: this action is not allowed by policy.",
    "hi": "रोका गया: नीति के अनुसार यह क्रिया अनुमत नहीं है।",  # NEEDS NATIVE REVIEW
    "bn": "বাধা দেওয়া হয়েছে: নীতিমালা অনুযায়ী এই কাজটি অনুমোদিত নয়।",  # NEEDS NATIVE REVIEW
}


def _select_variant(
    reason_code: str,
    decision: Decision,
    *,
    amount: str | None,
    allowed: str | None,
    spent: str | None,
    budget: str | None,
    tail_present: bool,
    payee: str | None,
) -> str:
    cause = decision.detail.get("cause")
    if reason_code == "OK":
        if amount and payee:
            return "with_amount_payee"
        if amount:
            return "with_amount"
        return "short"

    if reason_code == "TOOL_NOT_ALLOWED":
        if amount and allowed and payee:
            return "with_allowed_payee"
        if amount and tail_present:
            return "with_amount_tail"
        if amount:
            return "with_amount"
        return "short"

    if reason_code == "RECIPIENT_NOT_IN_CONTRACT":
        if amount and payee:
            return "with_amount_payee"
        if payee:
            return "with_payee"
        if amount:
            return "with_amount"
        return "short"

    if reason_code == "AMOUNT_OVER_LIMIT":
        if cause == "no_amount_limit" or decision.verdict == "ask":
            if amount and payee:
                return "no_amount_limit_with_amount_payee"
            if amount:
                return "no_amount_limit_with_amount"
            return "no_amount_limit_short"
        if cause == "invalid_amount":
            return "invalid_amount"
        if amount and allowed and payee:
            return "full"
        if amount and allowed:
            return "with_amount_allowed"
        if amount:
            return "with_amount"
        return "short"

    if reason_code == "BUDGET_EXCEEDED":
        if amount and spent and budget:
            return "full"
        if amount and budget:
            return "with_amount_budget"
        return "short"

    if reason_code == "TAINTED_ARGUMENT":
        if amount and allowed and payee:
            return "with_allowed_payee"
        if amount and payee:
            return "with_amount_payee"
        if amount:
            return "with_amount"
        if tail_present:
            return "with_tail"
        return "short"

    return "short"


def explain(decision: Decision, lang: str = "en", *, payee: str | None = None) -> str:
    """Render a safe, localized explanation for ``decision``."""
    target_lang = lang if lang in _SUPPORTED_LANGS else "en"
    variants = TEMPLATES.get((decision.reason_code, target_lang))
    if variants is None:
        return _FALLBACK_MESSAGES[target_lang]

    detail = decision.detail
    amount = _safe_inr(detail.get("amount"))
    allowed = _safe_inr(detail.get("allowed"))
    spent = _safe_inr(detail.get("spent"))
    budget = _safe_inr(detail.get("budget"))
    tail, tail_present = _safe_tail(detail)
    clean_payee = _sanitize_payee(payee)

    variant_key = _select_variant(
        decision.reason_code,
        decision,
        amount=amount,
        allowed=allowed,
        spent=spent,
        budget=budget,
        tail_present=tail_present,
        payee=clean_payee,
    )
    template = variants.get(variant_key) or variants["short"]
    return template.format(
        amount=amount or "0",
        allowed=allowed or "0",
        spent=spent or "0",
        budget=budget or "0",
        tail=tail,
        payee=clean_payee or "",
    )


def explain_all(decision: Decision, *, payee: str | None = None) -> dict[str, str]:
    """Return localized explanations keyed by ``en``, ``hi``, and ``bn``."""
    return {
        lang: explain(decision, lang=lang, payee=payee)
        for lang in _SUPPORTED_LANGS
    }
