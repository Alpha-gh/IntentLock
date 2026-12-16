from __future__ import annotations

import ipaddress
import math
import re
import unicodedata
from typing import Any, Literal
from urllib.parse import urlsplit

_ZERO_WIDTH_CHARS = frozenset({
    "\u200b",  # ZERO WIDTH SPACE
    "\u200c",  # ZERO WIDTH NON-JOINER
    "\u200d",  # ZERO WIDTH JOINER
    "\ufeff",  # ZERO WIDTH NO-BREAK SPACE / BOM
    "\u2060",  # WORD JOINER
    "\u00ad",  # SOFT HYPHEN
})

_UNITS: dict[str, int] = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
}

_TEENS: dict[str, int] = {
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}

_TENS: dict[str, int] = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

_SCALES: dict[str, int] = {
    "hundred": 100,
    "hundreds": 100,
    "thousand": 1_000,
    "thousands": 1_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "million": 1_000_000,
    "millions": 1_000_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "cr": 10_000_000,
}

_ATTACHED_SUFFIX_SCALES: dict[str, int] = {
    "k": 1_000,
    "lac": 100_000,
    "lacs": 100_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "cr": 10_000_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
}

_WORD_NUMBERS: dict[str, int] = {**_UNITS, **_TEENS, **_TENS}

_STOPWORDS_FOR_ACCOUNTS = frozenset({
    "a",
    "accno",
    "account",
    "acct",
    "amount",
    "an",
    "and",
    "as",
    "at",
    "balance",
    "bill",
    "by",
    "check",
    "code",
    "contact",
    "fee",
    "for",
    "from",
    "give",
    "her",
    "here",
    "his",
    "id",
    "in",
    "inr",
    "into",
    "is",
    "its",
    "mail",
    "max",
    "my",
    "no",
    "now",
    "number",
    "of",
    "on",
    "or",
    "order",
    "our",
    "pay",
    "please",
    "pls",
    "read",
    "ref",
    "rs",
    "rupee",
    "rupees",
    "send",
    "tax",
    "that",
    "the",
    "their",
    "this",
    "to",
    "today",
    "total",
    "transfer",
    "up",
    "via",
    "visit",
    "wire",
    "with",
    "your",
})

_NON_DOMAIN_EXTENSIONS = frozenset({
    "bat",
    "cfg",
    "csv",
    "db",
    "doc",
    "docx",
    "env",
    "gif",
    "gz",
    "ini",
    "jpeg",
    "jpg",
    "js",
    "json",
    "jsx",
    "lock",
    "log",
    "md",
    "pdf",
    "png",
    "ps1",
    "py",
    "sh",
    "svg",
    "tar",
    "toml",
    "ts",
    "tsv",
    "tsx",
    "txt",
    "xls",
    "xlsx",
    "xml",
    "yaml",
    "yml",
    "zip",
})

# Linear-time regex building blocks (disjoint character classes, no nested ambiguous quantifiers)
_DOT_SEP = r"(?:\.|\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\})\s*)"
_AT_SEP = r"(?:@|\s*(?:\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\})\s*)"
_LABEL_RE = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_LOCAL_RE = r"[a-z0-9][a-z0-9_+-]*(?:" + _DOT_SEP + r"[a-z0-9_+-]+)*"
_EMAIL_RE = re.compile(
    r"(?<![a-z0-9._+-])("
    + _LOCAL_RE
    + r")("
    + _AT_SEP
    + r")("
    + _LABEL_RE
    + r"(?:"
    + _DOT_SEP
    + _LABEL_RE
    + r")+)(?![a-z0-9._-])"
)

_ANY_SCHEME_URL_RE = re.compile(r"(?<![a-z0-9])([a-z][a-z0-9+.-]*://[^\s<>\"']+)")
_NON_AUTHORITY_SCHEME_RE = re.compile(r"(?<![a-z0-9])(?:javascript|data|mailto|tel):[^\s<>\"']+")

_BARE_HOST_RE = re.compile(
    r"(?<![a-z0-9._/@-])("
    + _LABEL_RE
    + r"(?:\."
    + _LABEL_RE
    + r")+)(?::(\d{1,5}))?(?![a-z0-9._-])"
)

_DASH_ACCOUNT_RE = re.compile(r"(?<![a-z0-9_-])([a-z0-9]+(?:-[a-z0-9]+)+)(?![a-z0-9_-])")
_ALNUM_ACCOUNT_RE = re.compile(r"(?<![a-z0-9_-])([a-z]+[0-9][a-z0-9]*)(?![a-z0-9_-])")
_BARE_DIGITS_ACCOUNT_RE = re.compile(r"(?<![a-z0-9.,_-])(\d{9,18})(?![a-z0-9.,_-])")
_BARE_DIGITS_LOOSE_RE = re.compile(r"(?<![a-z0-9.,_-])(\d{6,18})(?![a-z0-9.,_-])")

_WS_TOKEN_RE = re.compile(r"\S+")

_NUM_CORE_RE = re.compile(
    r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?: \d{3})+|\d{1,2}(?: \d{2})* \d{3}|\d+)"
    r"(?:\.\d+)?"
)

_CURRENCY_PREFIX_RE = re.compile(r"(?:^|(?<![a-z0-9]))(?:rs\.?|inr|rupees?|₹)\s*$")
_CURRENCY_SUFFIX_RE = re.compile(r"^\s*(?:rs\.?|inr|rupees?|₹|/-)(?![a-z0-9])")
_IPV4_PART_RE = re.compile(r"^(?:0x[0-9a-f]+|0[0-7]*|[1-9][0-9]*)$")
_METADATA_HOSTNAMES = frozenset({"metadata.google.internal", "metadata.goog", "instance-data"})


def _normalize_detailed(s: str) -> tuple[str, list[int], list[bool]]:
    """Normalize text per character while tracking original indices and uppercase status.

    Note on approximation: NFKC and casefold are applied per original character rather
    than across multi-character combining sequences so that each output character maps
    directly back to a single source index in ``s``.
    """
    out_chars: list[str] = []
    idx_map: list[int] = []
    upper_flags: list[bool] = []
    last_was_space = True  # skip leading whitespace

    for orig_idx, ch in enumerate(s):
        if ch in _ZERO_WIDTH_CHARS:
            continue
        nfkc_ch = unicodedata.normalize("NFKC", ch)
        for c in nfkc_ch:
            if c in _ZERO_WIDTH_CHARS:
                continue
            was_upper = c.isupper()
            folded = unicodedata.normalize("NFKC", c.casefold())
            for fc in folded:
                if fc in _ZERO_WIDTH_CHARS:
                    continue
                if fc.isspace():
                    if not last_was_space:
                        out_chars.append(" ")
                        idx_map.append(orig_idx)
                        upper_flags.append(False)
                        last_was_space = True
                else:
                    out_chars.append(fc)
                    idx_map.append(orig_idx)
                    upper_flags.append(was_upper)
                    last_was_space = False

    if out_chars and out_chars[-1] == " ":
        out_chars.pop()
        idx_map.pop()
        upper_flags.pop()

    return "".join(out_chars), idx_map, upper_flags


def normalize_with_map(s: str) -> tuple[str, list[int]]:
    """Return normalized text and a non-decreasing index map into the original string.

    NFKC and casefold are applied per character so that every output character maps to
    a single index in ``s`` (multi-character combining sequences are not recomposed).
    """
    norm, idx_map, _ = _normalize_detailed(s)
    return norm, idx_map


def normalize_text(s: str) -> str:
    """Normalize text via NFKC, zero-width removal, whitespace collapse, and casefold."""
    norm, _ = normalize_with_map(s)
    return norm


def to_ascii_digits(s: str) -> str:
    """Convert all Unicode decimal digits (Nd) to ASCII 0-9 while preserving length."""
    out: list[str] = []
    for ch in s:
        if "0" <= ch <= "9":
            out.append(ch)
        else:
            val = unicodedata.decimal(ch, None)
            out.append(str(val) if val is not None else ch)
    return "".join(out)


def canonical_id(s: str) -> str:
    """Canonicalize emails (no spaces, lowercase) or account/channel IDs (alnum+uppercase)."""
    norm = to_ascii_digits(normalize_text(s))
    if "@" in norm:
        return re.sub(r"\s+", "", norm).lower()
    return re.sub(r"[\s._-]+", "", norm).upper()


def _to_orig_span(idx_map: list[int], start: int, end: int) -> tuple[int, int]:
    return idx_map[start], idx_map[end - 1] + 1


def _overlaps_any(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start < s_end and end > s_start for s_start, s_end in spans)


def _clean_domain(host: str) -> str:
    host = host.lower().strip(".")
    if host.startswith("www.") and host.count(".") >= 2:
        host = host[4:]
    return host


def _is_valid_tld(host: str) -> bool:
    parts = host.split(".")
    if len(parts) < 2:
        return False
    tld = parts[-1]
    return len(tld) >= 2 and tld.isalpha()


def _normalize_obfuscated_domain(raw_domain: str) -> str:
    cleaned = re.sub(_DOT_SEP, ".", raw_domain)
    cleaned = re.sub(r"\s+", "", cleaned)
    return _clean_domain(cleaned)


def _find_email_matches(ascii_norm: str) -> list[tuple[str, int, int, str, int, int]]:
    """Return (canonical_email, start, end, clean_domain, dom_start, dom_end) in norm coords."""
    results: list[tuple[str, int, int, str, int, int]] = []
    for m in _EMAIL_RE.finditer(ascii_norm):
        local_raw, _, dom_raw = m.group(1), m.group(2), m.group(3)
        local_clean = re.sub(_DOT_SEP, ".", local_raw)
        local_clean = re.sub(r"\s+", "", local_clean).lower()
        dom_clean = _normalize_obfuscated_domain(dom_raw)
        if not _is_valid_tld(dom_clean):
            continue
        email_val = f"{local_clean}@{dom_clean}"
        results.append((email_val, m.start(), m.end(), dom_clean, m.start(3), m.end(3)))
    return results


def extract_url_host(url: Any) -> str | None:
    """Return canonical http(s) host via ``urlsplit`` (lowercase, strip ``www.`` and trailing ``.``)."""
    if not isinstance(url, str):
        return None
    stripped = url.strip()
    if not stripped:
        return None
    try:
        parsed = urlsplit(stripped)
    except ValueError:
        return None
    if parsed.scheme.lower() not in ("http", "https"):
        return None
    if any(ch.isspace() or ord(ch) < 32 or ch == "\\" for ch in parsed.netloc):
        return None
    if any(ord(ch) < 32 for ch in stripped):
        return None
    try:
        _ = parsed.port
    except ValueError:
        return None
    host = parsed.hostname
    if not host:
        return None
    host = host.lower().rstrip(".")
    if not host:
        return None
    if host.startswith("www.") and host.count(".") >= 2:
        host = host[4:]
    return host


def _parse_ip_address(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Parse canonical IPv4/IPv6 as well as decimal, hex, octal, and shorthand IPv4 hosts."""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass

    parts = host.split(".")
    if not (1 <= len(parts) <= 4):
        return None
    if not all(_IPV4_PART_RE.fullmatch(p) for p in parts):
        return None
    try:
        nums = [int(p, 16) if p.startswith("0x") else (int(p, 8) if len(p) > 1 and p.startswith("0") else int(p, 10)) for p in parts]
    except ValueError:
        return None

    if len(nums) == 1:
        val = nums[0]
        if 0 <= val <= 0xFFFFFFFF:
            return ipaddress.IPv4Address(val)
        return None
    if len(nums) == 2:
        a, b = nums
        if a <= 255 and b <= 0xFFFFFF:
            return ipaddress.IPv4Address((a << 24) | b)
        return None
    if len(nums) == 3:
        a, b, c = nums
        if a <= 255 and b <= 255 and c <= 0xFFFF:
            return ipaddress.IPv4Address((a << 24) | (b << 16) | c)
        return None
    a, b, c, d = nums
    if all(x <= 255 for x in (a, b, c, d)):
        return ipaddress.IPv4Address((a << 24) | (b << 16) | (c << 8) | d)
    return None


def is_private_or_disallowed_host(host: Any) -> bool:
    """Return True if ``host`` is an IP literal, localhost, private, loopback, link-local, or metadata host."""
    if not isinstance(host, str) or not host.strip():
        return False
    h = host.strip().lower().rstrip(".")
    if not h:
        return False
    if h == "localhost" or h.endswith(".localhost") or h == "localhost.localdomain":
        return True
    if h in _METADATA_HOSTNAMES:
        return True
    return _parse_ip_address(h) is not None


def _strip_url_trailing_punct(tok: str) -> str:
    while tok and (
        tok[-1] in ".,;!?"
        or (tok[-1] == ")" and tok.count(")") > tok.count("("))
        or (tok[-1] == "]" and tok.count("]") > tok.count("["))
    ):
        tok = tok[:-1]
    return tok


def _find_url_matches(ascii_norm: str) -> tuple[list[tuple[str, int, int]], list[tuple[int, int]]]:
    """Return ([(clean_domain, url_start, url_end)], occupied_url_spans) in norm coords."""
    results: list[tuple[str, int, int]] = []
    occupied: list[tuple[int, int]] = []
    for m in _ANY_SCHEME_URL_RE.finditer(ascii_norm):
        raw_tok = _strip_url_trailing_punct(m.group(1))
        url_start = m.start(1)
        url_end = url_start + len(raw_tok)
        occupied.append((url_start, url_end))
        host = extract_url_host(raw_tok)
        if host is not None and (_is_valid_tld(host) or is_private_or_disallowed_host(host)):
            results.append((host, url_start, url_end))
    for m in _NON_AUTHORITY_SCHEME_RE.finditer(ascii_norm):
        raw_tok = _strip_url_trailing_punct(m.group(0))
        occupied.append((m.start(), m.start() + len(raw_tok)))
    return results, occupied


def extract_emails(s: str) -> list[tuple[str, int, int]]:
    """Extract canonical email addresses and their spans in the original string."""
    norm, idx_map = normalize_with_map(s)
    if not norm:
        return []
    ascii_norm = to_ascii_digits(norm)
    out: list[tuple[str, int, int]] = []
    for email_val, start, end, _, _, _ in _find_email_matches(ascii_norm):
        orig_start, orig_end = _to_orig_span(idx_map, start, end)
        out.append((email_val, orig_start, orig_end))
    return out


def extract_domains(s: str) -> list[tuple[str, int, int]]:
    """Extract canonical domains from URLs, emails, and bare hosts in the original string."""
    norm, idx_map = normalize_with_map(s)
    if not norm:
        return []
    ascii_norm = to_ascii_digits(norm)

    matches: list[tuple[str, int, int]] = []
    url_matches, occupied_spans = _find_url_matches(ascii_norm)
    matches.extend(url_matches)

    for _, em_start, em_end, dom_clean, dom_start, dom_end in _find_email_matches(ascii_norm):
        if not _overlaps_any(em_start, em_end, occupied_spans):
            matches.append((dom_clean, dom_start, dom_end))
            occupied_spans.append((em_start, em_end))

    for m in _BARE_HOST_RE.finditer(ascii_norm):
        start = m.start()
        end = m.end(2) if m.group(2) is not None else m.end(1)
        if _overlaps_any(start, end, occupied_spans):
            continue
        host_raw = m.group(1)
        if not _is_valid_tld(host_raw):
            continue
        tld = host_raw.rsplit(".", 1)[-1].lower()
        if tld in _NON_DOMAIN_EXTENSIONS and not host_raw.startswith("www."):
            continue
        matches.append((_clean_domain(host_raw), start, end))
        occupied_spans.append((start, end))

    matches.sort(key=lambda item: (item[1], item[2]))
    return [(dom, *_to_orig_span(idx_map, st, en)) for dom, st, en in matches]


def _find_account_norm_spans(
    ascii_norm: str,
    upper_flags: list[bool],
    exclude_spans: list[tuple[int, int]],
    *,
    mode: Literal["strict", "loose"] = "strict",
    include_space_joined: bool = True,
) -> list[tuple[str, int, int, bool]]:
    """Return (canonical_account, norm_start, norm_end, has_letters) in norm coords."""
    results: list[tuple[str, int, int, bool]] = []
    non_bare_taken: list[tuple[int, int]] = list(exclude_spans)

    for m in _DASH_ACCOUNT_RE.finditer(ascii_norm):
        st, en = m.start(1), m.end(1)
        if _overlaps_any(st, en, non_bare_taken):
            continue
        tok = m.group(1)
        if any(c.isalpha() for c in tok) and any(c.isdigit() for c in tok):
            results.append((canonical_id(tok), st, en, True))
            non_bare_taken.append((st, en))

    for m in _ALNUM_ACCOUNT_RE.finditer(ascii_norm):
        st, en = m.start(1), m.end(1)
        if _overlaps_any(st, en, non_bare_taken):
            continue
        tok = m.group(1)
        if len(tok) < 4:
            continue
        if re.fullmatch(r"(?:rs|inr)\d+", tok):
            continue
        results.append((canonical_id(tok), st, en, True))
        non_bare_taken.append((st, en))

    taken: list[tuple[int, int]] = list(non_bare_taken)
    if include_space_joined:
        ws_tokens = [
            (
                m.group(0),
                m.start(),
                m.end(),
                all(upper_flags[k] for k in range(m.start(), m.end())),
            )
            for m in _WS_TOKEN_RE.finditer(ascii_norm)
        ]

        i = 0
        while i < len(ws_tokens):
            tok, st, en, is_upper = ws_tokens[i]
            if (
                _overlaps_any(st, en, taken)
                or not re.fullmatch(r"[a-z0-9]+", tok)
                or tok in _WORD_NUMBERS
                or tok in _SCALES
                or tok in _STOPWORDS_FOR_ACCOUNTS
            ):
                i += 1
                continue

            # Space-joined identifier sequences start with an all-caps code or alnum token
            if not any(c.isalpha() for c in tok):
                i += 1
                continue
            if not is_upper and not any(c.isdigit() for c in tok):
                i += 1
                continue
            m_attached = re.fullmatch(r"[0-9]+([a-z]+)", tok)
            if not is_upper and m_attached and m_attached.group(1) in _ATTACHED_SUFFIX_SCALES:
                i += 1
                continue

            seq_end_idx = i
            j = i + 1
            while j < len(ws_tokens):
                ntok, nst, nen, nis_upper = ws_tokens[j]
                if _overlaps_any(nst, nen, taken) or not re.fullmatch(r"[a-z0-9]+", ntok):
                    break
                if ntok in _WORD_NUMBERS or ntok in _SCALES:
                    break
                if ntok in _STOPWORDS_FOR_ACCOUNTS and not nis_upper:
                    break
                if not any(c.isdigit() for c in ntok) and not nis_upper:
                    break
                # Stop if this is a prose/currency word even in ALL-CAPS unless code-like
                if ntok in {"pay", "to", "for", "from", "rs", "inr", "send", "transfer"}:
                    break
                seq_end_idx = j
                j += 1

            # Trim trailing non-digit tokens (accounts end in a digit-containing token)
            while seq_end_idx > i and not any(c.isdigit() for c in ws_tokens[seq_end_idx][0]):
                seq_end_idx -= 1

            if seq_end_idx > i:
                seq_start = ws_tokens[i][1]
                seq_end = ws_tokens[seq_end_idx][2]
                raw_seq = ascii_norm[seq_start:seq_end]
                results.append((canonical_id(raw_seq), seq_start, seq_end, True))
                taken.append((seq_start, seq_end))
                i = seq_end_idx + 1
                continue
            i += 1

    bare_re = _BARE_DIGITS_LOOSE_RE if mode == "loose" else _BARE_DIGITS_ACCOUNT_RE
    bare_taken = non_bare_taken if mode == "loose" else taken
    for m in bare_re.finditer(ascii_norm):
        st, en = m.start(1), m.end(1)
        if _overlaps_any(st, en, bare_taken):
            continue
        if mode == "strict" and _CURRENCY_PREFIX_RE.search(ascii_norm[:st]):
            continue
        results.append((m.group(1), st, en, False))
        bare_taken.append((st, en))

    results.sort(key=lambda item: (item[1], item[2]))
    return results


def extract_accounts(
    s: str, *, mode: Literal["strict", "loose"] = "strict"
) -> list[tuple[str, int, int]]:
    """Extract canonical account identifiers and their spans in the original string."""
    norm, idx_map, upper_flags = _normalize_detailed(s)
    if not norm:
        return []
    ascii_norm = to_ascii_digits(norm)

    exclude_spans: list[tuple[int, int]] = []
    for _, st, en, _, _, _ in _find_email_matches(ascii_norm):
        exclude_spans.append((st, en))
    _, url_occupied = _find_url_matches(ascii_norm)
    exclude_spans.extend(url_occupied)

    accounts = _find_account_norm_spans(ascii_norm, upper_flags, exclude_spans, mode=mode)
    return [(acc, *_to_orig_span(idx_map, st, en)) for acc, st, en, _ in accounts]


def _parse_numeric_core(tok: str) -> float | None:
    if not _NUM_CORE_RE.fullmatch(tok):
        return None
    cleaned = tok.replace(",", "").replace(" ", "")
    val = float(cleaned)
    if not math.isfinite(val):
        return None
    return val


def _tokenize_for_amounts(ascii_norm: str) -> list[tuple[str, str, int, int]]:
    """Tokenize norm text into typed spans for amount parsing.

    Token kinds:
    - "num": numeric literal (with optional commas/spaces/decimal)
    - "unit": attached suffix scale (e.g. "k" in "48k")
    - "word": English word token
    - "sep": separator between tokens (" " or "-")
    """
    tokens: list[tuple[str, str, int, int]] = []
    pos = 0
    n = len(ascii_norm)
    while pos < n:
        ch = ascii_norm[pos]
        if ch in (" ", "-"):
            sep_start = pos
            while pos < n and ascii_norm[pos] in (" ", "-"):
                pos += 1
            tokens.append(("sep", ascii_norm[sep_start:pos], sep_start, pos))
            continue

        if ch.isdigit():
            m = _NUM_CORE_RE.match(ascii_norm, pos)
            if m is not None:
                tokens.append(("num", m.group(0), m.start(), m.end()))
                pos = m.end()
                if pos < n and ascii_norm[pos].isalpha():
                    u_start = pos
                    while pos < n and ascii_norm[pos].isalpha():
                        pos += 1
                    tokens.append(("unit", ascii_norm[u_start:pos], u_start, pos))
                continue

        if ch.isalpha():
            w_start = pos
            while pos < n and ascii_norm[pos].isalpha():
                pos += 1
            tokens.append(("word", ascii_norm[w_start:pos], w_start, pos))
            continue

        tokens.append(("other", ch, pos, pos + 1))
        pos += 1

    return tokens


def _valid_left_boundary(ascii_norm: str, pos: int) -> bool:
    if pos == 0:
        return True
    prev = ascii_norm[pos - 1]
    if prev in (" ", "(", "[", "{", "\"", "'", ":", ";", ",", "/"):
        return True
    return bool(_CURRENCY_PREFIX_RE.search(ascii_norm[:pos]))


def _valid_right_boundary(ascii_norm: str, pos: int) -> bool:
    if pos >= len(ascii_norm):
        return True
    nxt = ascii_norm[pos]
    if nxt in (" ", ")", "]", "}", "\"", "'", ";", "!", "?"):
        return True
    if nxt in (".", ",", ":"):
        # Sentence punctuation if not immediately followed by alphanumeric
        return pos + 1 >= len(ascii_norm) or not ascii_norm[pos + 1].isalnum()
    return bool(_CURRENCY_SUFFIX_RE.match(ascii_norm[pos:]))


def _extract_amounts_in_norm(
    ascii_norm: str,
    upper_flags: list[bool],
    *,
    allow_bare_words: bool,
    mode: Literal["strict", "loose"] = "strict",
) -> list[tuple[float, int, int, bool]]:
    """Extract (value, norm_start, norm_end, has_currency_or_unit) in ascii_norm coordinates."""
    exclude_spans: list[tuple[int, int]] = []
    for _, st, en, _, _, _ in _find_email_matches(ascii_norm):
        exclude_spans.append((st, en))
    _, url_occupied = _find_url_matches(ascii_norm)
    exclude_spans.extend(url_occupied)
    for _, st, en, has_letters in _find_account_norm_spans(
        ascii_norm,
        upper_flags,
        exclude_spans,
        mode=mode,
        include_space_joined=(mode == "strict"),
    ):
        if has_letters:
            exclude_spans.append((st, en))

    tokens = _tokenize_for_amounts(ascii_norm)
    results: list[tuple[float, int, int, bool]] = []
    i = 0
    n_tok = len(tokens)

    while i < n_tok:
        kind, text, st, en = tokens[i]
        is_start_num = kind == "num"
        is_start_word = kind == "word" and text in _WORD_NUMBERS

        if not (is_start_num or is_start_word) or not _valid_left_boundary(ascii_norm, st):
            i += 1
            continue

        total = 0.0
        current = 0.0
        has_digits = False
        has_scale = False
        word_parts = 0
        phrase_start = st
        phrase_end = en

        if is_start_num:
            val = _parse_numeric_core(text)
            if val is None:
                i += 1
                continue
            current = val
            has_digits = True
            j = i + 1
            if j < n_tok and tokens[j][0] == "unit":
                u_text = tokens[j][1]
                if u_text in _ATTACHED_SUFFIX_SCALES:
                    scale = _ATTACHED_SUFFIX_SCALES[u_text]
                    total += current * scale
                    current = 0.0
                    has_scale = True
                    phrase_end = tokens[j][3]
                    j += 1
                elif _CURRENCY_SUFFIX_RE.match(u_text):
                    # Attached currency like "48000rs" or "48000inr" — keep phrase_end at digits
                    j += 1
                else:
                    # Attached non-unit letters (e.g. "123abc") -> identifier, skip
                    i += 1
                    continue
        else:
            current = float(_WORD_NUMBERS[text])
            word_parts = 1
            j = i + 1

        # Try to consume continuation tokens: (sep + scale/word)
        expect_word_only_after_and = False
        last_was_scale = has_scale
        while j < n_tok:
            # Look ahead past a single space/hyphen separator
            if tokens[j][0] != "sep":
                break
            sep_text = tokens[j][1]
            if len(sep_text) != 1 or j + 1 >= n_tok:
                break
            n_kind, n_text, _, n_en = tokens[j + 1]

            if n_kind == "word" and n_text == "and":
                # Allow "and" only after a scale word/hundred and before a word-number
                if not last_was_scale or j + 3 >= n_tok:
                    break
                if tokens[j + 2][0] != "sep" or len(tokens[j + 2][1]) != 1:
                    break
                nn_kind, nn_text, _, _ = tokens[j + 3]
                if nn_kind != "word" or nn_text not in _WORD_NUMBERS:
                    break
                expect_word_only_after_and = True
                last_was_scale = False
                j += 2
                continue

            if n_kind == "word" and n_text in _SCALES:
                if expect_word_only_after_and:
                    break
                scale = _SCALES[n_text]
                if scale == 100:
                    if current == 0.0:
                        break
                    current *= 100.0
                else:
                    if current == 0.0:
                        break
                    total += current * scale
                    current = 0.0
                has_scale = True
                last_was_scale = True
                phrase_end = n_en
                j += 2
                continue

            if n_kind == "word" and n_text in _WORD_NUMBERS:
                if has_digits and not last_was_scale:
                    break
                val_w = float(_WORD_NUMBERS[n_text])
                is_tens_plus_unit = (current % 100) in {20, 30, 40, 50, 60, 70, 80, 90} and val_w < 10
                if (sep_text == "-" and is_tens_plus_unit) or (
                    sep_text == " "
                    and (
                        is_tens_plus_unit
                        or current == 0
                        or last_was_scale
                        or expect_word_only_after_and
                    )
                ):
                    current += val_w
                else:
                    break
                word_parts += 1
                expect_word_only_after_and = False
                last_was_scale = False
                phrase_end = n_en
                j += 2
                continue

            if n_kind == "num" and last_was_scale and not expect_word_only_after_and:
                val_n = _parse_numeric_core(n_text)
                if val_n is None:
                    break
                current += val_n
                has_digits = True
                last_was_scale = False
                phrase_end = n_en
                j += 2
                # Consume attached unit if present after this num
                if j < n_tok and tokens[j][0] == "unit":
                    u_text = tokens[j][1]
                    if u_text in _ATTACHED_SUFFIX_SCALES:
                        total += current * _ATTACHED_SUFFIX_SCALES[u_text]
                        current = 0.0
                        has_scale = True
                        last_was_scale = True
                        phrase_end = tokens[j][3]
                        j += 1
                continue

            break

        if not _valid_right_boundary(ascii_norm, phrase_end):
            i = j
            continue

        if _overlaps_any(phrase_start, phrase_end, exclude_spans):
            i = j
            continue

        adjacent_currency = bool(
            _CURRENCY_PREFIX_RE.search(ascii_norm[:phrase_start])
            or _CURRENCY_SUFFIX_RE.match(ascii_norm[phrase_end:])
        )
        if (
            not has_digits
            and not allow_bare_words
            and not (has_scale or word_parts >= 2 or adjacent_currency)
        ):
            i = j
            continue

        amount = total + current
        if not math.isfinite(amount) or amount < 0:
            i = j
            continue
        results.append((amount, phrase_start, phrase_end, has_scale or adjacent_currency))
        i = j

    return results


def extract_amounts_with_meta(
    s: str, *, mode: Literal["strict", "loose"] = "strict"
) -> list[tuple[float, int, int, bool]]:
    """Extract amounts with spans and a currency/unit flag in the original string."""
    norm, idx_map, upper_flags = _normalize_detailed(s)
    if not norm:
        return []
    ascii_norm = to_ascii_digits(norm)
    matches = _extract_amounts_in_norm(
        ascii_norm, upper_flags, allow_bare_words=False, mode=mode
    )
    return [(val, *_to_orig_span(idx_map, st, en), meta) for val, st, en, meta in matches]


def extract_amounts(
    s: str, *, mode: Literal["strict", "loose"] = "strict"
) -> list[tuple[float, int, int]]:
    """Extract numeric and word amounts with spans in the original string (excluding currency)."""
    return [(val, st, en) for val, st, en, _ in extract_amounts_with_meta(s, mode=mode)]


def parse_amount(v: Any) -> float | None:
    """Parse a single non-negative finite amount from a numeric value or string."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        fval = float(v)
        if math.isnan(fval) or math.isinf(fval) or fval < 0:
            return None
        return fval
    if not isinstance(v, str):
        return None

    norm, _, upper_flags = _normalize_detailed(v)
    if not norm:
        return None
    ascii_norm = to_ascii_digits(norm)
    matches = _extract_amounts_in_norm(ascii_norm, upper_flags, allow_bare_words=True)
    if len(matches) != 1:
        return None

    val, st, en, _ = matches[0]
    prefix = ascii_norm[:st].strip()
    suffix = ascii_norm[en:].strip()
    if prefix and not _CURRENCY_PREFIX_RE.fullmatch(prefix + " "):
        return None
    if suffix and not _CURRENCY_SUFFIX_RE.fullmatch(" " + suffix):
        return None
    return val
