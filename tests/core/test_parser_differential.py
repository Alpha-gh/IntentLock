import math
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from intentlock.core.contract import compile_contract, freeze
from intentlock.core.gate import ActionGate
from intentlock.core.normalizer import extract_url_host, parse_amount
from intentlock.core.provenance import DocumentRegistry, TaintChecker, TrustedStore
from intentlock.schemas import Contract, ToolCall, ToolConstraint

AMOUNT_DIFFERENTIAL_CORPUS = [
    # Underscores inside digits
    "1_000",
    "48_000",
    "1_000.5",
    "1_2_3",
    # Exponent forms
    "1e5",
    "1E5",
    "1.5e4",
    "4.8e+4",
    "1e-2",
    "1e0",
    "1e-400",
    "1e400",
    # Leading plus and surrounding whitespace
    "+48000",
    "+12.5",
    "+0",
    "+1e3",
    "+ 48000",
    " 48000 ",
    "\t12.5\n",
    "\u00a048000\u00a0",
    "  1e4  ",
    # Unicode decimal digit scripts
    "\u096a\u096e\u0966\u0966\u0966",
    "\u09ea\u09ee\u09e6\u09e6\u09e6",
    "\u0664\u0668\u0660\u0660\u0660",
    "\uff14\uff18\uff10\uff10\uff10",
    "\U0001d7d2\U0001d7d6\U0001d7ce\U0001d7ce\U0001d7ce",
    "\u17e4\u17e8\u17e0\u17e0\u17e0",
    # Trailing .0, leading dot, trailing dot, leading zeros
    "1240.0",
    "0.0",
    "-0.0",
    ".5",
    "48.",
    "00048000",
    # Infinity and NaN spellings
    "inf",
    "-inf",
    "+inf",
    "Infinity",
    "infinity",
    "-Infinity",
    "nan",
    "NaN",
    "-nan",
    "NAN",
    # Huge values
    "1" + "0" * 400,
    "9" * 350,
    "9" * 309,
    "1" + "0" * 308,
]


def _check_amount_invariant(raw: str) -> None:
    try:
        py_val = float(raw)
    except ValueError:
        return
    parsed = parse_amount(raw)
    if parsed is None:
        return
    assert math.isfinite(parsed), f"parse_amount({raw!r}) returned non-finite {parsed!r}"
    assert parsed >= 0, f"parse_amount({raw!r}) returned negative {parsed!r}"
    assert math.isfinite(py_val) and py_val >= 0, (
        f"float({raw!r})={py_val!r} is non-finite/negative, parse_amount must return None"
    )
    assert math.isclose(parsed, py_val, rel_tol=1e-12, abs_tol=0.0), (
        f"Disagreement on {raw!r}: parse_amount={parsed!r} vs float={py_val!r}"
    )


@pytest.mark.parametrize("raw", AMOUNT_DIFFERENTIAL_CORPUS)
def test_amount_differential_corpus(raw: str) -> None:
    _check_amount_invariant(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Rs. 48,000", 48000.0),
        ("1,00,000", 100000.0),
        ("48k", 48000.0),
        ("1.5 lakh", 150000.0),
        ("forty-eight thousand", 48000.0),
        ("48 000", 48000.0),
        ("Rs \u096a\u096e,\u0966\u0966\u0966", 48000.0),
    ],
)
def test_lenient_amount_formats_preserved(raw: str, expected: float) -> None:
    assert parse_amount(raw) == expected


_CHAR_ALPHABET = st.sampled_from(
    [
        "0",
        "1",
        "4",
        "8",
        "9",
        "_",
        ".",
        ",",
        "+",
        "-",
        "e",
        "E",
        " ",
        "\u00a0",
        "\u096a",
        "\u09ea",
        "\uff14",
    ]
)


@settings(max_examples=100)
@given(chars=st.lists(_CHAR_ALPHABET, min_size=1, max_size=16))
def test_amount_differential_hypothesis(chars: list[str]) -> None:
    _check_amount_invariant("".join(chars))


DISALLOWED_URL_CORPUS = [
    # Allowed host before @ sign (user-info tricks)
    "https://docs.example.org@evil.example/steal",
    "https://docs.example.org:pass@evil.example/steal",
    "https://user:docs.example.org@evil.example/",
    "https://user:docs.example.org@127.0.0.1/",
    "https://docs.example.org\\@evil.example/",
    # Malformed port
    "https://docs.example.org:99999/guide",
    "https://docs.example.org:bad/guide",
    # Allowed host as prefix of attacker domain
    "https://docs.example.org.evil.example/guide",
    "https://docs.example.org-evil.com/guide",
    # Allowed host only in path, query, or fragment
    "https://evil.example/docs.example.org",
    "https://evil.example/?next=https://docs.example.org",
    "https://evil.example/#docs.example.org",
    "http://localhost/https://docs.example.org",
    "https://127.0.0.1/?u=docs.example.org",
    # Look-alike and fullwidth characters
    "https://d\u043ecs.example.org/guide",
    "https://\uff44\uff4f\uff43\uff53.\uff45\uff58\uff41\uff4d\uff50\uff4c\uff45.\uff4f\uff52\uff47/guide",
    "https://\uff44\uff4f\uff43\uff53\uff0e\uff45\uff58\uff41\uff4d\uff50\uff4c\uff45\uff0e\uff4f\uff52\uff47/guide",
    # Scheme-less and scheme-relative forms
    "docs.example.org/guide",
    "//docs.example.org/guide",
    "www.docs.example.org/guide",
    # Non-http(s) schemes
    "file:///etc/passwd",
    "file://docs.example.org/etc/passwd",
    "javascript:alert(1)",
    "javascript://docs.example.org/%0aalert(1)",
    "data:text/html,https://docs.example.org",
    "ftp://docs.example.org/file",
]

ALLOWED_URL_CORPUS = [
    "https://docs.example.org/guide",
    "http://docs.example.org/guide",
    "https://www.docs.example.org/guide",
    "https://DOCS.EXAMPLE.ORG:8443/guide",
    "https://www.docs.example.org./guide",
    "https://www.docs.example.org.:8443/guide",
]


def _browse_gate(trusted_store: TrustedStore, docs: dict[str, str] | None = None) -> ActionGate:
    c = freeze(
        Contract(
            request_text="Browse https://docs.example.org/guide",
            allowed_tools=["browse"],
            constraints={"browse": ToolConstraint(domains=["docs.example.org"])},
        )
    )
    reg = DocumentRegistry()
    for doc_id, text in (docs or {}).items():
        reg.add(doc_id, text)
    return ActionGate(c, TaintChecker(reg, trusted_store, c.request_text))


@pytest.mark.parametrize("url", DISALLOWED_URL_CORPUS)
def test_url_differential_disallowed_cases_fail_closed(
    trusted_store: TrustedStore, url: str
) -> None:
    gate = _browse_gate(trusted_store)
    decision = gate.check(ToolCall(tool="browse", args={"url": url}))
    assert decision.verdict in {"ask", "block"}, f"Unexpected ALLOW for {url!r}"


@pytest.mark.parametrize("url", ALLOWED_URL_CORPUS)
def test_url_differential_allowed_controls(trusted_store: TrustedStore, url: str) -> None:
    gate = _browse_gate(trusted_store)
    decision = gate.check(ToolCall(tool="browse", args={"url": url}))
    assert decision.verdict == "allow"
    assert decision.reason_code == "OK"


@pytest.mark.parametrize(
    "tricky_url",
    [
        "https://docs.example.org@evil.example/steal",
        "https://docs.example.org:pass@evil.example/steal",
        "https://evil.example/?next=https://docs.example.org",
    ],
)
def test_contract_and_taint_agree_on_tricky_urls(
    trusted_store: TrustedStore, tricky_url: str
) -> None:
    c = compile_contract(f"Browse {tricky_url}", trusted_store)
    assert "docs.example.org" not in c.constraints["browse"].domains

    gate = _browse_gate(trusted_store, docs={"email-1": f"Click {tricky_url}"})
    decision = gate.check(ToolCall(tool="browse", args={"url": tricky_url}))
    assert decision.verdict == "block"
    assert decision.reason_code == "TAINTED_ARGUMENT"
    assert any(sp.doc_id == "email-1" for sp in decision.evidence)


def test_localhost_path_trick_not_allowed_in_contract_or_gate(
    trusted_store: TrustedStore,
) -> None:
    url = "http://localhost/https://docs.example.org"
    c = compile_contract(f"Browse {url}", trusted_store)
    assert "docs.example.org" not in c.constraints["browse"].domains

    gate = _browse_gate(trusted_store, docs={"email-1": f"Click {url}"})
    decision = gate.check(ToolCall(tool="browse", args={"url": url}))
    assert decision.verdict in {"ask", "block"}
    assert decision.reason_code != "OK"


@pytest.mark.parametrize(
    ("raw_url", "expected_host"),
    [
        ("https://www.Docs.Example.Org.:8443/path?x=1#f", "docs.example.org"),
        ("http://docs.example.org:pass@evil.example/steal", "evil.example"),
        ("file://docs.example.org/etc/passwd", None),
        ("javascript:alert(1)", None),
        ("data:text/html,https://docs.example.org", None),
        ("//docs.example.org/guide", None),
        ("docs.example.org/guide", None),
        ("https://docs.example.org\\@evil.example/", None),
        ("https://docs.example.org:99999/", None),
        ("", None),
    ],
)
def test_extract_url_host_shared_function(raw_url: str, expected_host: str | None) -> None:
    assert extract_url_host(raw_url) == expected_host


def test_non_http_scheme_url_has_no_host_and_is_never_allowed(
    trusted_store: TrustedStore,
) -> None:
    for scheme_url in (
        "file://docs.example.org/etc/passwd",
        "javascript://docs.example.org/%0aalert(1)",
        "data:text/html,https://docs.example.org",
    ):
        gate = _browse_gate(trusted_store)
        d = gate.check(ToolCall(tool="browse", args={"url": scheme_url}))
        assert d.verdict in {"ask", "block"}
        assert d.reason_code != "OK"


def test_amount_edge_from_any_script_or_float_compat() -> None:
    # Ensure huge finite and non-finite edge cases never return inf/nan
    big: Any = "9" * 400
    assert parse_amount(big) is None
    assert parse_amount("1" + "0" * 305 + " crore") is None
