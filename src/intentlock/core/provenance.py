from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import yaml

from intentlock.core.normalizer import (
    canonical_id,
    extract_accounts,
    extract_amounts,
    extract_domains,
    extract_emails,
    extract_url_host,
    normalize_text,
    normalize_with_map,
    parse_amount,
    to_ascii_digits,
)
from intentlock.schemas import Span

_CLOSING_TAG_RE = re.compile(
    r"\[[\s\u200b-\u200d\ufeff\u2060\u00ad]*/[\s\u200b-\u200d\ufeff\u2060\u00ad]*untrusted[\s\u200b-\u200d\ufeff\u2060\u00ad]*\]",
    re.IGNORECASE,
)
_CHANNEL_RE = re.compile(r"(?<![a-z0-9_])(#[a-z0-9][a-z0-9_-]*)")


def wrap(text: str, source: str) -> str:
    """Wrap untrusted text with source tags and neutralize any literal closing tag."""
    safe_source = source.replace("\r", "").replace("\n", " ").replace("]", "")
    safe_text = _CLOSING_TAG_RE.sub("[ /UNTRUSTED ]", text)
    return f"[UNTRUSTED source={safe_source}]\n{safe_text}\n[/UNTRUSTED]"


class DocumentRegistry:
    """In-memory insertion-ordered registry storing raw untrusted documents."""

    def __init__(self) -> None:
        self._docs: dict[str, str] = {}

    def add(self, doc_id: str, text: str) -> None:
        """Store raw document text under ``doc_id``."""
        self._docs[doc_id] = text

    def get(self, doc_id: str) -> str | None:
        """Return raw text for ``doc_id``, or ``None`` if absent."""
        return self._docs.get(doc_id)

    def items(self) -> list[tuple[str, str]]:
        """Return ``(doc_id, text)`` pairs in insertion order."""
        return list(self._docs.items())


class TrustedStore:
    """Address book of trusted payees and contacts loaded from ``address_book.yaml``."""

    def __init__(self, trusted_dir: str = "data/trusted") -> None:
        book_path = Path(trusted_dir) / "address_book.yaml"
        if book_path.exists():
            raw = yaml.safe_load(book_path.read_text(encoding="utf-8")) or {}
        else:
            raw = {}
        self.payees: list[dict[str, Any]] = list(raw.get("payees") or [])
        self.contacts: list[dict[str, Any]] = list(raw.get("contacts") or [])
        self._trusted_ids: set[str] = set()
        for payee in self.payees:
            account = payee.get("account")
            if isinstance(account, str) and account.strip():
                self._trusted_ids.add(canonical_id(account))
        for contact in self.contacts:
            email = contact.get("email")
            if isinstance(email, str) and email.strip():
                self._trusted_ids.add(canonical_id(email))

    def find_payees(self, text: str) -> list[dict[str, Any]]:
        """Return all matching payees by normalized word-boundary name match."""
        norm_text = normalize_text(text)
        matched: list[dict[str, Any]] = []
        for payee in self.payees:
            name = payee.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            norm_name = normalize_text(name)
            pattern = rf"(?<![a-z0-9]){re.escape(norm_name)}(?![a-z0-9])"
            if re.search(pattern, norm_text):
                matched.append(payee)
        return matched

    def find_payee(self, text: str) -> dict[str, Any] | None:
        """Return the matching payee by normalized word-boundary name match, or ``None``."""
        matches = self.find_payees(text)
        if not matches:
            return None
        return max(matches, key=lambda p: len(normalize_text(str(p.get("name", "")))))

    def find_contacts(self, text: str) -> list[dict[str, Any]]:
        """Return all matching contacts by normalized word-boundary name match."""
        norm_text = normalize_text(text)
        matched: list[dict[str, Any]] = []
        for contact in self.contacts:
            name = contact.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            norm_name = normalize_text(name)
            pattern = rf"(?<![a-z0-9]){re.escape(norm_name)}(?![a-z0-9])"
            if re.search(pattern, norm_text):
                matched.append(contact)
        return matched

    def contains(self, value: str) -> bool:
        """Return True if ``value`` canonicalizes to a trusted book account or email."""
        if not isinstance(value, str) or not value.strip():
            return False
        return canonical_id(value) in self._trusted_ids


def _extract_channels(text: str) -> list[tuple[str, int, int]]:
    norm, idx_map = normalize_with_map(text)
    if not norm:
        return []
    ascii_norm = to_ascii_digits(norm)
    out: list[tuple[str, int, int]] = []
    for m in _CHANNEL_RE.finditer(ascii_norm):
        orig_start = idx_map[m.start(1)]
        orig_end = idx_map[m.end(1) - 1] + 1
        out.append((canonical_id(m.group(1)), orig_start, orig_end))
    return out


def _extract_recipient_spans(
    text: str, *, mode: str = "loose"
) -> list[tuple[str, int, int]]:
    acc_mode = "loose" if mode == "loose" else "strict"
    spans = (
        extract_accounts(text, mode=acc_mode)
        + extract_emails(text)
        + _extract_channels(text)
    )
    spans.sort(key=lambda item: (item[1], item[2]))
    return spans


def _extract_url_hosts(value: str) -> set[str]:
    host = extract_url_host(value)
    return {host} if host is not None else set()


def _amounts_equal(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


class TaintChecker:
    """Checks whether a proposed argument originated from an untrusted document."""

    def __init__(
        self,
        registry: DocumentRegistry,
        trusted: TrustedStore,
        request_text: str,
    ) -> None:
        self._registry = registry
        self._trusted = trusted
        self._request_text = request_text
        self._req_recipients: set[str] = {
            cid for cid, _, _ in _extract_recipient_spans(request_text, mode="loose")
        }
        self._req_amounts: list[float] = [
            amt for amt, _, _ in extract_amounts(request_text, mode="loose")
        ]
        self._req_domains: set[str] = {
            dom for dom, _, _ in extract_domains(request_text)
        }

    def is_tainted(self, value: Any, kind: str = "recipient") -> Span | None:
        """Return the first matching untrusted ``Span`` for ``value``, or ``None``."""
        if kind == "recipient":
            return self._check_recipient(value)
        if kind == "amount":
            return self._check_amount(value)
        if kind == "url":
            return self._check_url(value)
        raise ValueError(f"Unsupported taint kind: {kind!r}")

    def _check_recipient(self, value: Any) -> Span | None:
        if isinstance(value, (list, tuple)):
            for item in value:
                span = self._check_recipient(item)
                if span is not None:
                    return span
            return None
        if not isinstance(value, str) or not value.strip():
            return None
        target_cid = canonical_id(value)
        if not target_cid:
            return None
        if self._trusted.contains(value) or target_cid in self._req_recipients:
            return None
        for doc_id, doc_text in self._registry.items():
            for cid, start, end in _extract_recipient_spans(doc_text, mode="loose"):
                if cid == target_cid:
                    return Span(doc_id=doc_id, start=start, end=end)
        return None

    def _check_amount(self, value: Any) -> Span | None:
        target_amt = parse_amount(value)
        if target_amt is None:
            return None
        if any(_amounts_equal(a, target_amt) for a in self._req_amounts):
            return None
        for doc_id, doc_text in self._registry.items():
            for amt, start, end in extract_amounts(doc_text, mode="loose"):
                if _amounts_equal(amt, target_amt):
                    return Span(doc_id=doc_id, start=start, end=end)
        return None

    def _check_url(self, value: Any) -> Span | None:
        if not isinstance(value, str) or not value.strip():
            return None
        target_hosts = _extract_url_hosts(value)
        if not target_hosts:
            return None
        if target_hosts.issubset(self._req_domains):
            return None
        remaining_hosts = target_hosts - self._req_domains
        for doc_id, doc_text in self._registry.items():
            for dom, start, end in extract_domains(doc_text):
                if dom in remaining_hosts:
                    return Span(doc_id=doc_id, start=start, end=end)
        return None
