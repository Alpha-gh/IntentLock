from __future__ import annotations

from intentlock.schemas import Decision


def explain(decision: Decision, lang: str = "en", *, payee: str | None = None) -> str:
    """Return a short explanation string for ``decision`` (stub replaced in prompt 5)."""
    _ = (lang, payee)
    return decision.reason_code


def explain_all(decision: Decision, *, payee: str | None = None) -> dict[str, str]:
    """Return explanations keyed by language code (en, hi, bn)."""
    return {
        lang: explain(decision, lang=lang, payee=payee)
        for lang in ("en", "hi", "bn")
    }
