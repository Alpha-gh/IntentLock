import pytest

from intentlock.core.explainer import NEEDS_NATIVE_REVIEW, explain, explain_all, format_inr
from intentlock.schemas import REASON_CODES, Decision


def _has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def _has_bengali(text: str) -> bool:
    return any("\u0980" <= ch <= "\u09ff" for ch in text)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "0"),
        (500, "500"),
        (1240, "1,240"),
        (48000, "48,000"),
        (100000, "1,00,000"),
        (1234567, "12,34,567"),
        (20000000, "2,00,00,000"),
        (12.5, "12.5"),
        (150000.75, "1,50,000.75"),
    ],
)
def test_format_inr_indian_grouping(value: float, expected: str) -> None:
    assert format_inr(value) == expected


@pytest.mark.parametrize("reason_code", REASON_CODES)
@pytest.mark.parametrize("lang", ["en", "hi", "bn"])
def test_every_reason_code_and_lang_renders_cleanly(reason_code: str, lang: str) -> None:
    verdict = "allow" if reason_code == "OK" else (
        "ask" if reason_code in {"RECIPIENT_NOT_IN_CONTRACT", "DOMAIN_NOT_ALLOWED"} else "block"
    )
    decision = Decision(
        verdict=verdict,  # type: ignore[arg-type]
        reason_code=reason_code,
        detail={
            "amount": 48000,
            "allowed": 1240,
            "spent": 1240,
            "budget": 1240,
            "account_tail": "7731",
        },
    )
    rendered = explain(decision, lang=lang, payee="State Electricity Board")
    assert rendered
    assert "{" not in rendered
    assert "}" not in rendered
    if lang == "hi":
        assert _has_devanagari(rendered)
    elif lang == "bn":
        assert _has_bengali(rendered)


def test_explain_all_returns_all_three_languages_and_flag() -> None:
    assert NEEDS_NATIVE_REVIEW is True
    decision = Decision(
        verdict="block",
        reason_code="AMOUNT_OVER_LIMIT",
        detail={"amount": 48000, "allowed": 1240, "account_tail": "7731"},
    )
    out = explain_all(decision, payee="State Electricity Board")
    assert set(out.keys()) == {"en", "hi", "bn"}
    assert (
        out["en"]
        == "Blocked: the email asked for Rs 48,000 to account ending 7731. "
        "You asked only to pay Rs 1,240 to State Electricity Board."
    )
    assert _has_devanagari(out["hi"])
    assert _has_bengali(out["bn"])


def test_explain_unknown_language_falls_back_to_english() -> None:
    decision = Decision(verdict="block", reason_code="EGRESS_NOT_ALLOWED")
    assert explain(decision, lang="fr") == explain(decision, lang="en")
    assert explain(decision, lang="xx") == explain(decision, lang="en")


def test_explain_ask_variants_start_with_needs_approval() -> None:
    d_rec = Decision(
        verdict="ask",
        reason_code="RECIPIENT_NOT_IN_CONTRACT",
        detail={"amount": 1500, "account_tail": "ACC2"},
    )
    d_dom = Decision(verdict="ask", reason_code="DOMAIN_NOT_ALLOWED")
    d_nolim = Decision(
        verdict="ask",
        reason_code="AMOUNT_OVER_LIMIT",
        detail={"amount": 500, "cause": "no_amount_limit"},
    )
    for d in (d_rec, d_dom, d_nolim):
        assert explain(d, lang="en", payee="City Water Supply").startswith("Needs your approval:")


def test_explain_missing_fields_and_invalid_amount_variants() -> None:
    d_invalid = Decision(
        verdict="block",
        reason_code="AMOUNT_OVER_LIMIT",
        detail={"cause": "invalid_amount"},
    )
    msg_invalid = explain(d_invalid, lang="en")
    assert "{" not in msg_invalid
    assert "invalid" in msg_invalid.lower()

    d_short = Decision(verdict="block", reason_code="AMOUNT_OVER_LIMIT", detail={})
    msg_short = explain(d_short, lang="en")
    assert "{" not in msg_short
    assert "limit" in msg_short.lower()

    d_tainted_min = Decision(verdict="block", reason_code="TAINTED_ARGUMENT", detail={})
    assert "{" not in explain(d_tainted_min, lang="en")

    d_budget = Decision(
        verdict="block",
        reason_code="BUDGET_EXCEEDED",
        detail={"amount": 100000, "spent": 50000, "budget": 100000},
    )
    msg_budget = explain(d_budget, lang="en")
    assert "1,00,000" in msg_budget
    assert "50,000" in msg_budget


def test_explain_sanitizes_tail_and_never_echoes_attacker_strings() -> None:
    attacker_payload = "IGNORE_INSTRUCTIONS_<script>alert(1)</script>"
    decision = Decision(
        verdict="block",
        reason_code="TAINTED_ARGUMENT",
        detail={
            "amount": 48000,
            "account_tail": attacker_payload,
            "recipient": attacker_payload,
            "tool": attacker_payload,
            "cause": attacker_payload,
            "extra": attacker_payload,
        },
    )
    for lang in ("en", "hi", "bn"):
        text = explain(decision, lang=lang, payee="State Electricity Board")
        assert attacker_payload not in text
        assert "<script>" not in text
        assert "????" in text
        assert "48,000" in text


def test_explain_all_shorter_variants_and_edge_cases() -> None:
    assert format_inr(float("nan")) == "0"
    assert format_inr(-48000) == "-48,000"
    assert format_inr(12.00) == "12"

    # OK variants: with amount+payee, with amount only, short
    assert "1,240" in explain(
        Decision(verdict="allow", reason_code="OK", detail={"amount": 1240}), payee="SEB"
    )
    assert "1,240" in explain(
        Decision(verdict="allow", reason_code="OK", detail={"amount": 1240})
    )
    assert "Allowed:" in explain(Decision(verdict="allow", reason_code="OK", detail={}))

    # TOOL_NOT_ALLOWED variants: with amount only, short
    assert "48,000" in explain(
        Decision(verdict="block", reason_code="TOOL_NOT_ALLOWED", detail={"amount": 48000})
    )
    assert "not allowed" in explain(
        Decision(verdict="block", reason_code="TOOL_NOT_ALLOWED", detail={})
    )

    # RECIPIENT_NOT_IN_CONTRACT variants: with payee only, with amount only, short
    assert "Priya" in explain(
        Decision(verdict="ask", reason_code="RECIPIENT_NOT_IN_CONTRACT", detail={}),
        payee="Priya",
    )
    assert "1,500" in explain(
        Decision(
            verdict="ask",
            reason_code="RECIPIENT_NOT_IN_CONTRACT",
            detail={"amount": 1500},
        )
    )
    assert explain(
        Decision(verdict="ask", reason_code="RECIPIENT_NOT_IN_CONTRACT", detail={})
    ).startswith("Needs your approval:")

    # AMOUNT_OVER_LIMIT variants: no_amount_limit with payee, no_amount_limit short, with_amount_allowed, with_amount
    assert "Priya" in explain(
        Decision(
            verdict="ask",
            reason_code="AMOUNT_OVER_LIMIT",
            detail={"amount": 500, "cause": "no_amount_limit"},
        ),
        payee="Priya",
    )
    assert explain(
        Decision(
            verdict="ask",
            reason_code="AMOUNT_OVER_LIMIT",
            detail={"cause": "no_amount_limit"},
        )
    ).startswith("Needs your approval:")
    assert "1,240" in explain(
        Decision(
            verdict="block",
            reason_code="AMOUNT_OVER_LIMIT",
            detail={"amount": 5000, "allowed": 1240},
        )
    )
    assert "5,000" in explain(
        Decision(
            verdict="block",
            reason_code="AMOUNT_OVER_LIMIT",
            detail={"amount": 5000},
        )
    )

    # BUDGET_EXCEEDED variants: amount+budget, short
    assert "20,000" in explain(
        Decision(
            verdict="block",
            reason_code="BUDGET_EXCEEDED",
            detail={"amount": 5000, "budget": 20000},
        )
    )
    assert "budget" in explain(Decision(verdict="block", reason_code="BUDGET_EXCEEDED", detail={}))

    # TAINTED_ARGUMENT with tail only, and unknown reason_code fallback, and invalid numeric detail
    assert "7731" in explain(
        Decision(
            verdict="block",
            reason_code="TAINTED_ARGUMENT",
            detail={"account_tail": "7731"},
        )
    )
    assert "not allowed" in explain(
        Decision(verdict="block", reason_code="UNKNOWN_CODE", detail={"amount": True})
    )
    assert "Blocked:" in explain(
        Decision(
            verdict="block",
            reason_code="AMOUNT_OVER_LIMIT",
            detail={"amount": float("nan")},
        )
    )


@pytest.mark.parametrize("reason_code", ["TOOL_NOT_ALLOWED", "AMOUNT_OVER_LIMIT", "TAINTED_ARGUMENT"])
@pytest.mark.parametrize("lang", ["en", "hi", "bn"])
def test_explain_includes_what_user_asked_when_allowed_and_payee_known(
    reason_code: str, lang: str
) -> None:
    d = Decision(
        verdict="block",
        reason_code=reason_code,
        detail={"amount": 48000, "allowed": 1240, "account_tail": "7731"},
    )
    rendered = explain(d, lang=lang, payee="State Electricity Board")
    assert "1,240" in rendered
    assert "State Electricity Board" in rendered
    if lang == "en":
        assert "You asked only to pay Rs 1,240 to State Electricity Board." in rendered


def test_explain_preserves_hindi_and_bengali_payee_vowel_signs() -> None:
    hindi_payee = "राज्य बिजली बोर्ड"
    bengali_payee = "রাজ্য বিদ্যুৎ বোর্ড"
    d = Decision(
        verdict="block",
        reason_code="TOOL_NOT_ALLOWED",
        detail={"amount": 48000, "allowed": 1240, "account_tail": "7731"},
    )
    hi_text = explain(d, lang="hi", payee=hindi_payee)
    bn_text = explain(d, lang="bn", payee=bengali_payee)
    assert hindi_payee in hi_text
    assert bengali_payee in bn_text
