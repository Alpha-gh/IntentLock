# Spec: core/explainer.py
Purpose: render safe, user-readable explanations of Gate decisions in English, Hindi, and Bengali.
API:
- format_inr(x: float) -> str: format numbers with Indian digit grouping (48000 -> "48,000", 100000 -> "1,00,000").
- explain(decision: Decision, lang: str = "en", *, payee: str | None = None) -> str: unknown lang falls back to "en".
- explain_all(decision: Decision, *, payee: str | None = None) -> dict[str, str]: returns keys "en", "hi", "bn".
Templates:
- Keyed by (reason_code, lang) across all 8 REASON_CODES in schemas.py and languages en, hi, bn.
- Wording adapts to detail: cause="no_amount_limit" (ASK), cause="invalid_amount" (BLOCK), and shorter forms when amount, tail, or payee is absent. When both allowed amount and payee are known, TOOL_NOT_ALLOWED, AMOUNT_OVER_LIMIT, and TAINTED_ARGUMENT include what the user asked ("You asked only to pay Rs {allowed} to {payee}." and en/hi/bn equivalents).
- All ASK reasons begin with "Needs your approval:" in English (and localized equivalents in hi/bn).
- Module sets NEEDS_NATIVE_REVIEW = True with explicit comments on Hindi and Bengali text.
Safety:
- Interpolate only numeric fields from Decision.detail via format_inr, account_tail matching ^[A-Z0-9]{1,4}$ (else "????"), and the explicit payee argument.
- _sanitize_payee preserves Unicode letters, combining/spacing vowel signs (Mn/Mc, such as Devanagari and Bengali matras), digits, spaces, and basic punctuation, strips control/format characters, and caps to 60 characters.
- Never echo untrusted or arbitrary strings from Decision.detail (such as recipient, tool, or attacker text).
