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
