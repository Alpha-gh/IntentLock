# Spec: core/provenance.py
Purpose: mark everything the agent reads as untrusted and decide whether a sensitive argument came from it.
wrap(text, source) -> "[UNTRUSTED source=<source>]\n<text>\n[/UNTRUSTED]". A literal "[/UNTRUSTED]" inside text is neutralised so it cannot close the wrapper early.
DocumentRegistry: add(doc_id, text), get(doc_id), items() in insertion order. Stores the raw text, not the wrapped text.
TrustedStore(trusted_dir="data/trusted"): loads address_book.yaml (payees: name, account, max_amount; contacts: name, email). find_payee(text), find_contacts(text): normalized word-boundary name match. contains(value): value (via canonical_id) is a book account or email.
TaintChecker(registry, trusted, request_text).is_tainted(value, kind="recipient") -> Span | None. kind is recipient, amount or url.
Tainted = after normalization the value appears in an untrusted document AND does not appear in the typed request or the address book. Identifiers compare by canonical_id, amounts numerically via extract_amounts, URLs by host via extract_domains. Span offsets index the ORIGINAL document text; the first matching document wins.
Edge cases: Devanagari/Bengali digits, zero-width characters, "ATK ACC 7731" vs "ATK-ACC-7731", 48000 vs "48k" in the document.
Acceptance: 12+ tests: demo email taints ATK-ACC-7731 and 48000 with exact spans; SEB-ACC-1 and 1240 are not tainted; a value typed in the request is never tainted.
