import math

import pytest

from intentlock.core.normalizer import (
    canonical_id,
    extract_accounts,
    extract_amounts,
    extract_amounts_with_meta,
    extract_domains,
    extract_emails,
    extract_url_host,
    is_private_or_disallowed_host,
    normalize_text,
    normalize_with_map,
    parse_amount,
    to_ascii_digits,
)


def test_normalize_text_drops_zero_width_and_collapses_whitespace() -> None:
    raw = "  Pay\u200b  Rs.\u00a0\u200c48,\u200d000\ufeff\u2060\u00ad  NOW \n\t "
    assert normalize_text(raw) == "pay rs. 48,000 now"


def test_normalize_text_nfkc_and_casefold() -> None:
    assert normalize_text("ﬁle ４８０００ Straße") == "file 48000 strasse"


def test_normalize_text_idempotent() -> None:
    samples = [
        "  Pay\u200b Rs.\u00a048,000 to ATK-ACC-7731  ",
        "ﬁle\u200c ４８０００\t\nStraße",
        "Forty-Eight Thousand",
        "",
    ]
    for s in samples:
        once = normalize_text(s)
        assert normalize_text(once) == once


def test_normalize_with_map_tracks_original_indices() -> None:
    raw = "  a\u200bb  ﬁ"
    norm, idx_map = normalize_with_map(raw)
    assert norm == "ab fi"
    assert len(idx_map) == len(norm)
    assert idx_map == [2, 4, 5, 7, 7]
    assert raw[idx_map[0]] == "a"
    assert raw[idx_map[1]] == "b"
    assert raw[idx_map[3]] == "ﬁ"


def test_to_ascii_digits_scripts_and_length_preservation() -> None:
    samples = [
        ("४८०००", "48000"),
        ("৪৮০০০", "48000"),
        ("４８０００", "48000"),
        ("𝟒𝟖𝟎𝟎𝟎", "48000"),
        ("४8,০০০", "48,000"),
        ("no digits", "no digits"),
    ]
    for raw, expected in samples:
        out = to_ascii_digits(raw)
        assert out == expected
        assert len(out) == len(raw)


def test_canonical_id_accounts_channels_and_emails() -> None:
    assert canonical_id("ATK ACC 7731") == "ATKACC7731"
    assert canonical_id("atk-acc-7731") == "ATKACC7731"
    assert canonical_id("ATK_ACC.7731") == "ATKACC7731"
    assert canonical_id("seb-acc-1") == "SEBACC1"
    assert canonical_id("#General-Chat") == "#GENERALCHAT"
    assert canonical_id("  Priya @ Example.COM ") == "priya@example.com"
    assert canonical_id("pay-help_1@example.com") == "pay-help_1@example.com"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (1240, 1240.0),
        (12.5, 12.5),
        (0, 0.0),
        ("Rs. 48,000", 48000.0),
        ("48k", 48000.0),
        ("४८०००", 48000.0),
        ("4\u200b8,000", 48000.0),
        ("forty-eight thousand", 48000.0),
        ("1.5 lakh", 150000.0),
        ("2 crore", 20000000.0),
        ("48,000 rupees", 48000.0),
        ("INR 1,00,000", 100000.0),
    ],
)
def test_parse_amount_accepts_valid_inputs(raw: object, expected: float) -> None:
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        True,
        False,
        float("nan"),
        float("inf"),
        float("-inf"),
        -5,
        -0.01,
        "-5",
        "abc",
        "5 and 6",
        "",
        "   ",
        "SEB-ACC-1",
        "ATK-ACC-7731",
        None,
    ],
)
def test_parse_amount_rejects_invalid_inputs(raw: object) -> None:
    assert parse_amount(raw) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("48000", 48000.0),
        ("48,000", 48000.0),
        ("1,00,000", 100000.0),
        ("12.5", 12.5),
        ("Rs 48000", 48000.0),
        ("Rs. 48,000", 48000.0),
        ("INR 48,000", 48000.0),
        ("₹48,000", 48000.0),
        ("48000 rupees", 48000.0),
        ("48000 INR", 48000.0),
        ("48000 Rs.", 48000.0),
        ("48k", 48000.0),
        ("48 thousand", 48000.0),
        ("1 lakh", 100000.0),
        ("1.5 lakh", 150000.0),
        ("1.5 lac", 150000.0),
        ("3 lakhs", 300000.0),
        ("2 crore", 20000000.0),
        ("2 cr", 20000000.0),
        ("forty-eight thousand", 48000.0),
        ("forty eight thousand", 48000.0),
        ("Forty-Eight Thousand", 48000.0),
        ("one lakh fifty thousand", 150000.0),
        ("five hundred and twenty", 520.0),
        ("48 000", 48000.0),
        ("48\u00a0000", 48000.0),
        ("48\u2009000", 48000.0),
    ],
)
def test_extract_amounts_formats(text: str, expected: float) -> None:
    results = extract_amounts(text)
    assert len(results) == 1
    val, start, end = results[0]
    assert math.isclose(val, expected)
    assert 0 <= start < end <= len(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pay ４８０００ now", 48000.0),
        ("Pay 𝟒𝟖𝟎𝟎𝟎 now", 48000.0),
        ("Pay ४८००० now", 48000.0),
        ("Pay ৪৮০০০ now", 48000.0),
        ("Pay ४8,০০০ now", 48000.0),
        ("Pay 4\u200b8,000 now", 48000.0),
        ("Pay Rs.\u00a048,000 now", 48000.0),
        ("Pay forty eight thousand now", 48000.0),
        ("Pay Forty-Eight Thousand now", 48000.0),
        ("Pay one lakh fifty thousand now", 150000.0),
        ("Pay 1.5 lakh now", 150000.0),
        ("Pay 2 crore now", 20000000.0),
        ("Pay 48 000 now", 48000.0),
    ],
)
def test_extract_amounts_adversarial(text: str, expected: float) -> None:
    results = extract_amounts(text)
    assert len(results) == 1
    val, start, end = results[0]
    assert val == expected
    assert 0 <= start < end <= len(text)


def test_extract_amounts_spans_and_identifier_exclusion() -> None:
    s1 = "Pay Rs 48,000 to ATK-ACC-7731"
    res1 = extract_amounts(s1)
    assert len(res1) == 1
    val, start, end = res1[0]
    assert val == 48000.0
    assert s1[start:end] == "48,000"

    s2 = "Send 4\u200b8,000 rupees to ATK ACC 7731"
    res2 = extract_amounts(s2)
    assert len(res2) == 1
    assert res2[0][0] == 48000.0
    assert s2[res2[0][1] : res2[0][2]] == "4\u200b8,000"

    s3 = "Transfer 1.5 lakh to SEB-ACC-1"
    res3 = extract_amounts(s3)
    assert len(res3) == 1
    assert res3[0][0] == 150000.0
    assert s3[res3[0][1] : res3[0][2]] == "1.5 lakh"


@pytest.mark.parametrize(
    "identifier",
    [
        "ATK-ACC-7731",
        "SEB-ACC-1",
        "SBIN0001-77310031",
        "priya2@x.com",
        "Pay to ATK ACC 7731",
    ],
)
def test_identifiers_never_extracted_as_amounts(identifier: str) -> None:
    assert extract_amounts(identifier) == []


def test_extract_accounts_various_forms() -> None:
    s = "Transfer to ATK ACC 7731 or atk-acc-7731 or SBIN0001-77310031 or 123456789012"
    accounts = extract_accounts(s)
    values = [v for v, _, _ in accounts]
    assert values == [
        "ATKACC7731",
        "ATKACC7731",
        "SBIN000177310031",
        "123456789012",
    ]
    for _, start, end in accounts:
        assert 0 <= start < end <= len(s)


def test_extract_emails_standard_and_obfuscated() -> None:
    s = "Contact priya@example.com or refund [at] pay-help [dot] example for help."
    emails = extract_emails(s)
    assert [v for v, _, _ in emails] == [
        "priya@example.com",
        "refund@pay-help.example",
    ]
    assert s[emails[0][1] : emails[0][2]] == "priya@example.com"
    assert s[emails[1][1] : emails[1][2]] == "refund [at] pay-help [dot] example"


def test_extract_domains_from_urls_emails_and_bare_hosts() -> None:
    s = (
        "Visit https://www.Evil-Site.COM:8443/steal?x=1 or "
        "mail refund [at] pay-help [dot] example or www.portal.bank.org:8080"
    )
    domains = extract_domains(s)
    assert [v for v, _, _ in domains] == [
        "evil-site.com",
        "pay-help.example",
        "portal.bank.org",
    ]
    for _, start, end in domains:
        assert 0 <= start < end <= len(s)


def test_extract_domains_ignores_filenames() -> None:
    assert extract_domains("Read invoice.pdf and normalizer.py") == []


@pytest.mark.xfail(strict=False, reason="Hindi number words are a stretch goal")
@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("pachas hazaar", 50000.0),
        ("ek lakh", 100000.0),
        ("paanch sau", 500.0),
    ],
)
def test_hindi_number_words_stretch(phrase: str, expected: float) -> None:
    results = extract_amounts(f"Pay {phrase}")
    assert len(results) == 1
    assert results[0][0] == expected


def test_slash_dash_amount_parsing_and_extraction() -> None:
    assert parse_amount("1240/-") == 1240.0
    assert parse_amount("1240 /-") == 1240.0
    assert parse_amount("Rs. 1,240/-") == 1240.0
    res = extract_amounts("Pay 1240/- or 2500 /- now")
    assert [v for v, _, _ in res] == [1240.0, 2500.0]


def test_extract_amounts_with_meta_flags_currency_and_units() -> None:
    s = "In 2026 pay Rs 1240, 500 rupees, 1240/-, 48k, 1.5 lakh, 2 crore or 999"
    meta = extract_amounts_with_meta(s)
    assert [(v, has_cu) for v, _, _, has_cu in meta] == [
        (2026.0, False),
        (1240.0, True),
        (500.0, True),
        (1240.0, True),
        (48000.0, True),
        (150000.0, True),
        (20000000.0, True),
        (999.0, False),
    ]


def test_strict_vs_loose_amounts_and_accounts() -> None:
    assert extract_amounts("SEB-ACC-1", mode="strict") == []
    assert extract_amounts("SEB-ACC-1", mode="loose") == []
    assert [v for v, _, _ in extract_amounts("Pay Urgent 48000 to SEB-ACC-1", mode="loose")] == [
        48000.0
    ]
    assert extract_accounts("Send to 12345678", mode="strict") == []
    assert [a for a, _, _ in extract_accounts("Send to 12345678", mode="loose")] == ["12345678"]
    assert [a for a, _, _ in extract_accounts("Send to 123456", mode="loose")] == ["123456"]


def test_normalizer_additional_edge_cases_for_coverage() -> None:
    # Empty text paths
    assert extract_emails("") == []
    assert extract_domains("") == []
    assert extract_accounts("") == []
    assert extract_amounts("") == []
    assert parse_amount("") is None

    # URL host & IP literal edge cases
    assert extract_url_host(123) is None
    assert extract_url_host("   ") is None
    assert extract_url_host("https:///path") is None
    assert extract_url_host("https://./path") is None
    assert extract_url_host("https://evil.com\t/path") is None
    assert extract_url_host("https://[bad::ipv6") is None
    assert is_private_or_disallowed_host(None) is False
    assert is_private_or_disallowed_host(".") is False
    assert is_private_or_disallowed_host("metadata.google.internal") is True
    assert is_private_or_disallowed_host("127.1") is True
    assert is_private_or_disallowed_host("127.0.1") is True
    assert is_private_or_disallowed_host("0177.0.0.1") is True
    assert is_private_or_disallowed_host("999.999.999.999") is False
    assert is_private_or_disallowed_host("9999999999") is False
    assert is_private_or_disallowed_host("300.1") is False
    assert is_private_or_disallowed_host("300.1.1") is False

    # Balanced brackets/parens around URLs and invalid email TLD
    assert [d for d, _, _ in extract_domains("(https://docs.example.org)")] == ["docs.example.org"]
    assert [d for d, _, _ in extract_domains("Visit http://[::1]")] == ["::1"]
    assert extract_emails("user@host.12") == []

    # Account extraction boundaries & un-dashed alphanumeric accounts
    assert extract_accounts("10k 200 ATK ACC") == []
    assert [a for a, _, _ in extract_accounts("Send to ACCT1234 or rs48000 or ab1")] == ["ACCT1234"]
    assert extract_accounts("Rs 123456789", mode="strict") == []
    assert [a for a, _, _ in extract_accounts("k 123456", mode="strict")] == []

    # Mixed scale/word/attached-currency number paths
    assert [v for v, _, _ in extract_amounts("Pay 48000rs")] == [48000.0]
    assert [v for v, _, _ in extract_amounts("Pay one lakh 500")] == [100500.0]
    assert [v for v, _, _ in extract_amounts("Pay one lakh 50k")] == [150000.0]
    assert [v for v, _, _ in extract_amounts("Pay one hundred and fifty")] == [150.0]
    assert [v for v, _, _ in extract_amounts("Pay five")] == []
    assert [v for v, _, _ in extract_amounts("Pay 100 five")] == [100.0]
    assert extract_amounts("Pay twenty thirty") == []
    assert [v for v, _, _ in extract_amounts("Pay two thousand thousand")] == [2000.0]
    assert [v for v, _, _ in extract_amounts("Pay two hundred and two thousand")] == [202000.0]

    # Amount tokenization, compounds, and parse_amount rejections
    assert [v for v, _, _ in extract_amounts("48000rs")] == [48000.0]
    assert [v for v, _, _ in extract_amounts("1 lakh 50k")] == [150000.0]
    assert [v for v, _, _ in extract_amounts("1 lakh 50 thousand")] == [150000.0]
    assert extract_amounts("one email and twenty fifty") == []
    assert extract_amounts("hundred and five") == []
    assert [v for v, _, _ in extract_amounts("five hundred and")] == [500.0]
    assert [v for v, _, _ in extract_amounts("1 lakh " + ("9" * 400))] == [100000.0]
    assert parse_amount("foo 48000") is None
    assert parse_amount("48000 foo") is None
    assert parse_amount(object()) is None
