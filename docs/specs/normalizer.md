# Spec: core/normalizer.py
Purpose: make every comparison (gate, contract validation, taint) immune to unicode, digit-script and number-format tricks.
Functions (pure, typed):
- normalize_text(s) -> str: NFKC, drop zero-width (U+200B, U+200C, U+200D, U+FEFF, U+2060, U+00AD), collapse whitespace, casefold.
- normalize_with_map(s) -> (str, list[int]): same text plus, per output char, its index in the original s. Used to report spans in the ORIGINAL text.
- to_ascii_digits(s) -> str: every Unicode decimal digit (Devanagari, Bengali, ...) -> 0-9, length preserving.
- canonical_id(s) -> str: for comparing ids. Emails: normalized, spaces removed, lowercase. Others (accounts, channels): normalized, drop spaces - _ . and uppercase. "ATK ACC 7731" == "atk-acc-7731".
- parse_amount(v) -> float | None: for call args. int/float (not bool, NaN, inf, negative) or a string that is exactly one amount ("Rs. 48,000", "48k", "४८०००"). Otherwise None. Differential rule: whenever float(s) succeeds, parse_amount(s) returns None or the exact same finite non-negative value (overflowing digit strings and unit-multiplied overflows return None, never inf).
- extract_amounts(s, *, mode="strict") -> list[(value, start, end)] in the ORIGINAL string; span covers number + unit word, not the currency marker.
- extract_amounts_with_meta(s, *, mode="strict") -> list[(value, start, end, has_currency_or_unit)]: same extraction plus a boolean indicating whether a currency marker (Rs, Rs., INR, rupees, rupee sign, /-) or unit (k, thousand, lakh, crore, ...) was present.
- extract_url_host(url) -> str | None: shared URL host parser using urllib.parse.urlsplit for http(s) schemes only; lowercased, trailing dot and leading www. stripped, keeping IP literals and localhost; rejects non-http(s) schemes, scheme-less/scheme-relative URLs, invalid ports, and authority whitespace/backslashes.
- is_private_or_disallowed_host(host) -> bool: returns True for any IP literal (dotted, IPv6, decimal, hex, octal), localhost, loopback, private, link-local, or cloud-metadata host.
- extract_accounts(s, *, mode="strict") / extract_emails / extract_domains(s) -> list[(canonical value, start, end)]. URL spans are claimed in full using extract_url_host (preserving IP literals and localhost) so userinfo, path, query, fragment, and non-http(s) URIs never leak inner domains.
Extraction modes:
- strict (default, used by contract compilation): keeps full identifier exclusion and 9-18 digit bare accounts.
- loose (used only by taint detection): never drops an amount because of a nearby space-separated word, and treats bare digit strings of 6 or more digits as accounts. Over-matching in loose mode can only turn an ASK into a BLOCK, never grant ALLOW.
Amount formats: 48000, 48,000, Indian grouping 1,00,000, decimals, Rs / Rs. / INR / rupees / Rupee-sign prefix or suffix, "/-" suffix ("1240/-", "1240 /-"), 48k, 48 thousand, 1 lakh, 1.5 lakh, lac/lakhs, 2 crore/cr, English number words (forty-eight thousand, one lakh fifty thousand), space-grouped "48 000" (also NBSP, thin space), other digit scripts, mixed-script digits, zero-width characters inside numbers.
Never an amount: digits inside identifiers (ATK-ACC-7731, SEB-ACC-1, SBIN0001-77310031, priya2@x.com).
Stretch (xfail tests): Hindi number words (pachas hazaar = 50000, ek lakh, paanch sau).
Accounts: letter and digit groups joined by space, dash or nothing (ATK-ACC-7731, ATK ACC 7731, SBIN0001-77310031) and bare 9-18 digit numbers. Emails: also "name [at] host [dot] tld" forms. Domains: from URLs, emails and bare hosts; lowercase, strip port and leading www.
Acceptance: 30+ tests; hypothesis: inserting zero-width characters anywhere never changes extracted values; spans always index the original string; normalize_text is idempotent.
Known limits: look-alike letters (letter O for 0), text inside images.
