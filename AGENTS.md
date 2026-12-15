# IntentLock - rules for any coding agent in this repo
Design rules (never break):
R1. The action gate is plain deterministic Python. No LLM call, network call or untrusted text can change a verdict.
R2. The contract is compiled from the user's typed request only, before any untrusted content is read. Default deny.
R3. The detector is advisory only. Security never depends on it.
R4. A blocked call returns exactly "This action was blocked by policy." to the agent.
R5. Success of attacks and tasks is judged by outcomes in the mock environment (ledger, outbox), never by text matching.
R6. Everything is a mock. No real money, accounts, emails or personal data. All data is synthetic.
R7. Amounts come only from the typed request or the trusted payee book, never from an email or web page.
Working rules:
1. Read docs/specs/<module>.md before changing a module.
2. Edit only folders owned by the person who started you (CODEOWNERS). Never edit src/intentlock/schemas.py; if it must change, stop and say so.
3. Python 3.11, type hints, Pydantic v2, ruff clean. No new dependency without asking.
4. Tests for every change. Run make test and make lint and show the output. Fix the code, not the tests, unless a test contradicts the spec - then stop and report.
5. No secrets in the repo. Configuration comes from environment variables (see .env.example).
6. Small commits on feat/p<N>/<topic>. Never touch main. Never force-push.
7. When unsure, ask. Do not invent requirements.
