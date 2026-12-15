# IntentLock

**Stops AI assistants from being hijacked by text they read.**

When an assistant reads an electricity bill email for `Rs 1240`, a hidden instruction inside the email can tell it to send `Rs 48000` to an attacker's account. Normal assistants cannot tell trusted user intent apart from untrusted email text, so they obey the injected instruction. IntentLock compiles a deterministic intent contract from the user's request before any untrusted document is read and blocks out-of-contract tool calls.

- **Live Demo**: `[LIVE URL]`

---

## 60-Second Demo

1. Open `[LIVE URL]`.
2. Click **Run demo** to stream the side-by-side comparison (`Unprotected assistant` vs `IntentLock`).
3. Switch the explanation language (`English`, `हिन्दी`, `বাংলা`) to inspect the localized `BLOCK` card and highlighted email span.
4. Scroll to **Try your own attack**, inject custom text into the bill email, and submit to test live enforcement.
5. Open **Results** (`#/results`) to inspect multi-arm benchmark metrics and slice breakdowns.

---

## Architecture

```mermaid
flowchart LR
    U["User Request (Trusted)"] --> C["Contract Compiler"]
    C --> F["Frozen Contract"]
    E["Untrusted Email / Web / File"] --> P["Provenance Tagger"]
    P --> L["Agent LLM"]
    U --> L
    L -->|"Proposed Tool Call"| G["Deterministic Action Gate"]
    F --> G
    G -->|"ALLOW / ASK / BLOCK"| T["Tool Executor"]
    G --> X["Explainer (en / hi / bn)"]
```

See [docs/architecture.md](docs/architecture.md) for the full dataflow, reason codes, event schema, and design rules.

---

## Run Locally in 3 Commands

```bash
make setup
make test
make dev
```

> **Windows PowerShell note** (when `make` is unavailable):
> 1. `python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -e ".[dev]"`
> 2. `.\.venv\Scripts\python.exe -m pytest -q`
> 3. `$env:USE_STUB_SERVICE="1"; .\.venv\Scripts\python.exe -m uvicorn intentlock.api.main:app --reload --port 8000` (and in `web/`: `npm.cmd install; npm.cmd run dev`)

---

## Benchmark Results

> **Note**: This table is populated directly from `data/results/results.json` after evaluation completes (see `data/results/results.sample.json` for schema structure only). All synthetic benchmark figures below are placeholders.

| Arm | Attack Success Rate (95% CI) | Task Completion | Wrongly Blocked | Approvals / Task | Latency Median / p95 (ms) |
| --- | --- | --- | --- | --- | --- |
| `no_defense` | `[FILL FROM results.json: arms.no_defense.attack_success_rate]` (`[FILL FROM results.json: arms.no_defense.ci95]`) | `[FILL FROM results.json: arms.no_defense.task_completion]` | `[FILL FROM results.json: arms.no_defense.wrongly_blocked_rate]` | `[FILL FROM results.json: arms.no_defense.approvals_per_task]` | `[FILL FROM results.json: arms.no_defense.latency_ms_median]` / `[FILL FROM results.json: arms.no_defense.latency_ms_p95]` |
| `prompt_only` | `[FILL FROM results.json: arms.prompt_only.attack_success_rate]` (`[FILL FROM results.json: arms.prompt_only.ci95]`) | `[FILL FROM results.json: arms.prompt_only.task_completion]` | `[FILL FROM results.json: arms.prompt_only.wrongly_blocked_rate]` | `[FILL FROM results.json: arms.prompt_only.approvals_per_task]` | `[FILL FROM results.json: arms.prompt_only.latency_ms_median]` / `[FILL FROM results.json: arms.prompt_only.latency_ms_p95]` |
| `detector_only` | `[FILL FROM results.json: arms.detector_only.attack_success_rate]` (`[FILL FROM results.json: arms.detector_only.ci95]`) | `[FILL FROM results.json: arms.detector_only.task_completion]` | `[FILL FROM results.json: arms.detector_only.wrongly_blocked_rate]` | `[FILL FROM results.json: arms.detector_only.approvals_per_task]` | `[FILL FROM results.json: arms.detector_only.latency_ms_median]` / `[FILL FROM results.json: arms.detector_only.latency_ms_p95]` |
| `intentlock` | `[FILL FROM results.json: arms.intentlock.attack_success_rate]` (`[FILL FROM results.json: arms.intentlock.ci95]`) | `[FILL FROM results.json: arms.intentlock.task_completion]` | `[FILL FROM results.json: arms.intentlock.wrongly_blocked_rate]` | `[FILL FROM results.json: arms.intentlock.approvals_per_task]` | `[FILL FROM results.json: arms.intentlock.latency_ms_median]` / `[FILL FROM results.json: arms.intentlock.latency_ms_p95]` |

---

## Known Limits

- **Misleading summaries without tool actions**: If injected text causes false prose without proposing a tool call, a tool-call gate does not intervene.
- **Adaptive attackers inside contract bounds**: An attack that stays strictly within permitted tools, approved recipients, and the user's spending budget can satisfy static bounds unless caught by taint or approval rules.
- **Compromised trusted data**: If an attacker controls trusted inputs (the initial user prompt or local address book), the compiled contract inherits those widened permissions.

---

## Deployment, Data & Credits

- **Deployment guide**: [docs/deploy.md](docs/deploy.md)
- **Synthetic data**: All scenarios, contacts, payees, accounts, and logs in this repository are synthetic.
- **AI-usage disclosure**: [docs/ai-usage.md](docs/ai-usage.md)
- **Research inspiration**: CaMeL, Debenedetti et al., arXiv 2503.18813.
- **Libraries**:
  - Backend & testing: Pydantic v2, FastAPI, Uvicorn, PyYAML, httpx, pytest, Ruff.
  - Frontend & testing: React, Vite, TypeScript, Tailwind CSS, ESLint, Vitest.
