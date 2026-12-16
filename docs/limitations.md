# IntentLock Known Limitations

1. **Attacks needing no tool action**: If an allowed read tool (such as `read_email` or `read_file`) ingests a misleading or fabricated document, an agent can still produce a deceptive summary for the user without calling any blocked write or transfer tool.
2. **Attacker-controlled trusted data**: Entries in `data/trusted/address_book.yaml` are treated as trusted ground truth; if that file is poisoned, malicious accounts or contacts would be treated as trusted.
3. **User mistakes**: If a user mistypes an amount or recipient in their request, or approves an unsafe `ASK` prompt, the gate faithfully enforces what the user authorized.
4. **Hijacked typed request**: IntentLock assumes the typed `user_request` itself comes from the authentic user before untrusted context is read; tampering with the prompt before `compile_contract` is outside the threat model.
5. **Look-alike characters (homoglyphs)**: `core/normalizer.py` applies NFKC and digit-script normalization, not visual confusable folding (for example, Latin letter `O` used in place of digit `0`).
6. **Hindi number words**: Transliterated Hindi number words (such as `pachas hazaar` or `ek lakh`) are currently unimplemented stretch cases and are not parsed as numeric amounts.
7. **Single-run budget scope**: `ActionGate.spent` tracks cumulative spending for one `start()` session only; there is no cross-run or daily spending ledger across separate runs.
8. **Approval fatigue**: Repeated `ASK` prompts or overly permissive `ApprovalPolicy(mode="sensible")` caps in `address_book.yaml` can still lead to unintended approvals.
9. **Hindi and Bengali text pending native review**: Non-English keyword lists in `core/contract.py` and Hindi/Bengali explanation templates in `core/explainer.py` (`NEEDS_NATIVE_REVIEW = True`) have not yet been reviewed by native speakers.
10. **Mock tools only**: All accounts, payments, emails, files, and web endpoints are synthetic mocks; IntentLock does not connect to real financial, email, or external production systems.
11. **Private and local hosts blocked**: Loopback, `localhost`, private-network, link-local, and cloud-metadata hosts are blocked even when explicitly typed in the user request.
12. **LLM contract compiler only narrows**: Any LLM-assisted contract compilation is strictly intersected with the deterministic rule-based contract and can never add tools, recipients, domains, egress, or higher limits.
13. **Unknown payees are blocked**: Naming a payee absent from `address_book.yaml` (without an explicit typed account ID) leaves payment tools ungranted, producing a `BLOCK` rather than an `ASK`.
14. **Typed amounts override payee caps**: If the user explicitly types an amount higher than the payee's `max_amount` in `address_book.yaml`, the typed amount is accepted as requested.
15. **Shared multi-payee limit**: When multiple payees are matched in one request, one per-call `max_amount` constraint applies uniformly across them rather than separate per-payee limits.
16. **Sensible approval scope**: `ApprovalPolicy(mode="sensible")` trusts `address_book.yaml`, so a hijacked agent can at most redirect a payment to another address-book payee within that payee's cap, never to an external account.
17. **No support for transliterated Hindi number words**: Spelled-out transliterated Hindi numbers (`pachas hazaar`, `ek lakh`, `paanch sau`) are unsupported and excluded from amount parsing.
