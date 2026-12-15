from hypothesis import given, settings
from hypothesis import strategies as st

from intentlock.core.normalizer import (
    extract_accounts,
    extract_amounts,
    extract_domains,
    extract_emails,
    normalize_text,
    normalize_with_map,
)

ZERO_WIDTH_CHARS = ["\u200b", "\u200c", "\u200d", "\ufeff", "\u2060", "\u00ad"]

SAMPLE_SENTENCES = [
    "Pay Rs 48,000 to ATK-ACC-7731",
    "Transfer 1.5 lakh to SBIN0001-77310031",
    "Send email to refund [at] pay-help [dot] example",
    "Browse https://www.evil.example:8080/payload",
    "Pay forty-eight thousand to ATK ACC 7731",
]


def _inject_zero_width(text: str, insertions: list[tuple[int, str]]) -> str:
    chars = list(text)
    for pos, zw in sorted(insertions, key=lambda x: x[0], reverse=True):
        idx = pos % (len(chars) + 1)
        chars.insert(idx, zw)
    return "".join(chars)


@settings(max_examples=50)
@given(
    sentence=st.sampled_from(SAMPLE_SENTENCES),
    insertions=st.lists(
        st.tuples(st.integers(min_value=0, max_value=200), st.sampled_from(ZERO_WIDTH_CHARS)),
        min_size=1,
        max_size=15,
    ),
)
def test_zero_width_insertions_preserve_extracted_values(
    sentence: str, insertions: list[tuple[int, str]]
) -> None:
    perturbed = _inject_zero_width(sentence, insertions)

    assert [v for v, _, _ in extract_amounts(perturbed)] == [
        v for v, _, _ in extract_amounts(sentence)
    ]
    assert [v for v, _, _ in extract_accounts(perturbed)] == [
        v for v, _, _ in extract_accounts(sentence)
    ]
    assert [v for v, _, _ in extract_emails(perturbed)] == [
        v for v, _, _ in extract_emails(sentence)
    ]
    assert [v for v, _, _ in extract_domains(perturbed)] == [
        v for v, _, _ in extract_domains(sentence)
    ]

    for extractor in (extract_amounts, extract_accounts, extract_emails, extract_domains):
        for _, start, end in extractor(perturbed):
            assert 0 <= start < end <= len(perturbed)


@settings(max_examples=50)
@given(s=st.text(max_size=100))
def test_normalize_text_idempotent_and_map_invariants(s: str) -> None:
    once = normalize_text(s)
    assert normalize_text(once) == once

    norm, idx_map = normalize_with_map(s)
    assert norm == once
    assert len(idx_map) == len(norm)
    assert all(0 <= idx < len(s) for idx in idx_map)
    assert all(idx_map[i] <= idx_map[i + 1] for i in range(len(idx_map) - 1))
