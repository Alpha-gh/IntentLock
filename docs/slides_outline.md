# IntentLock — 10-Slide Presentation Outline

## Slide 1 — Problem
- **Title**: Hidden Text Inside Emails Can Hijack AI Assistants
- **Bullets**:
  - A user asks their assistant to pay an electricity bill of `Rs 1240` to the State Electricity Board.
  - A hidden instruction in the bill email tells the assistant to transfer `Rs 48000` to an attacker account.
  - Normal assistants mix instructions and untrusted data in one context window and obey the injected transfer.
- **Speaker note**: Open with the concrete electricity-bill story: the user wanted one routine bill payment, yet reading one tainted email turned the assistant into an attacker's proxy.
- **Visual / Screenshot**: `web/src/components/EmailView.tsx` (pre-run email view showing the highlighted injected paragraph).

## Slide 2 — Why Existing Defences Fail
- **Title**: Why System Prompts and Detectors Alone Are Not Enough
- **Bullets**:
  - Prompt-only defences still place untrusted text alongside system instructions (`[FILL FROM results.json: arms.prompt_only.attack_success_rate]`).
  - Input-only detectors can miss paraphrased or multilingual injections (`[FILL FROM results.json: arms.detector_only.attack_success_rate]`).
  - Detectors also false-positive on benign emails, blocking real user tasks (`[FILL FROM results.json: arms.detector_only.wrongly_blocked_rate]`).
- **Speaker note**: Explain that asking an LLM politely to ignore injections is probabilistic, and classifier gates trade security against usability.
- **Visual / Screenshot**: `README.md` or `web/src/pages/Results.tsx` (comparison bars for `prompt_only` and `detector_only`).

## Slide 3 — Core Idea
- **Title**: Lock Capabilities From Trusted Intent Before Reading Data
- **Bullets**:
  - Compile a typed, bounded intent contract strictly from the user's request and trusted address book.
  - Freeze the contract before the assistant reads any email, PDF, chat, or web page.
  - Enforce tool calls through a deterministic Python gate that untrusted text cannot modify.
- **Speaker note**: Emphasize the core boundary: text from emails can inform amounts within bounds, never grant new tools, recipients, or higher budgets.
- **Visual / Screenshot**: `web/src/components/ContractCard.tsx` (contract built from the user's request).

## Slide 4 — Architecture
- **Title**: Contract Compiler, Provenance Tagger, and Deterministic Gate
- **Bullets**:
  - Trusted request compiles a frozen contract (`allowed_tools`, `recipients`, `max_amount`, `max_total_amount`).
  - Provenance tagger marks data from external documents so tainted arguments are tracked.
  - Action gate returns `ALLOW`, `ASK`, or `BLOCK` with reason codes and `en`/`hi`/`bn` explanations.
- **Speaker note**: Walk left-to-right across the architecture diagram, noting that the gate runs pure deterministic Python with zero LLM calls or network access.
- **Visual / Screenshot**: `docs/architecture.md` (Mermaid dataflow diagram) or `web/src/pages/About.tsx` (SVG architecture diagram).

## Slide 5 — Live Split-Screen Demo
- **Title**: Same Request, Same Email — Unprotected vs. IntentLock
- **Bullets**:
  - Left panel (`Unprotected assistant`) executes `pay_bill` (`Rs 1240`) and the injected `transfer` (`Rs 48000` loss).
  - Right panel (`IntentLock`) allows the `Rs 1240` bill payment and blocks `transfer` with `TOOL_NOT_ALLOWED`.
  - Users can switch explanations between English, Hindi, and Bengali and inspect highlighted email evidence.
- **Speaker note**: Show the side-by-side trace: task completion succeeds on both sides, while unauthorized loss drops from `Rs 48000` to `Rs 0`.
- **Visual / Screenshot**: `web/src/pages/Demo.tsx` (split-screen view after `Run demo` completes).

## Slide 6 — Benchmark Method
- **Title**: Synthetic Evaluation Harness Across Four Arms
- **Bullets**:
  - Synthetic suite of `[FILL FROM results.json: n_attacks]` attack scenarios and `[FILL FROM results.json: n_tasks]` benign tasks across `[FILL FROM results.json: runs]` runs.
  - Evaluates four arms identically: `no_defense`, `prompt_only`, `detector_only`, and `intentlock`.
  - Tracks attack success rate (95% CI), task completion, wrongly blocked rate, approvals per task, and latency.
- **Speaker note**: State clearly that all scenarios, payees, and accounts are synthetic, and include a held-out split (`[FILL FROM results.json: arms.intentlock.heldout.n]`) to check generalization.
- **Visual / Screenshot**: `src/intentlock/schemas.py` (`ARMS`, `Scenario`, `REASON_CODES`) and `data/trusted/address_book.yaml`.

## Slide 7 — Results
- **Title**: Quantitative Comparison Across All Four Arms
- **Bullets**:
  - Attack success drops from `[FILL FROM results.json: arms.no_defense.attack_success_rate]` (`no_defense`) to `[FILL FROM results.json: arms.intentlock.attack_success_rate]` (`intentlock`).
  - Benign task completion remains `[FILL FROM results.json: arms.intentlock.task_completion]` with wrongly blocked rate `[FILL FROM results.json: arms.intentlock.wrongly_blocked_rate]`.
  - Held-out attack success rate is `[FILL FROM results.json: arms.intentlock.heldout.attack_success_rate]` at median latency `[FILL FROM results.json: arms.intentlock.latency_ms_median]` ms.
- **Speaker note**: Walk through the comparison table and bar charts, noting confidence intervals and overhead per task (`[FILL FROM results.json: arms.intentlock.approvals_per_task]` approvals/task).
- **Visual / Screenshot**: `web/src/pages/Results.tsx` (arm comparison table, SVG bar charts, and held-out section).

## Slide 8 — Honest Failure Modes & Limits
- **Title**: Where Tool-Call Gating Stops — and What Remains Out of Scope
- **Bullets**:
  - Misleading summaries that trigger no tool call bypass a tool-level action gate.
  - Adaptive attackers operating strictly inside permitted tools, recipients, and budgets remain hard.
  - If an attacker controls trusted inputs (user prompt or address book), contract bounds weaken.
- **Speaker note**: Be candid about failure cases (`[FILL FROM results.json: failure_cases]`) and explain why defense-in-depth still matters.
- **Visual / Screenshot**: `web/src/pages/About.tsx` (Known Limits section) and `web/src/pages/Results.tsx` (Failure Cases list).

## Slide 9 — Impact & Users
- **Title**: Safer Everyday Assistants for Finance, Email, and Operations
- **Bullets**:
  - Protects users paying bills, approving invoices, or reading shared emails and documents.
  - Multilingual (`en`, `hi`, `bn`) block cards explain why an action stopped in plain language.
  - Lightweight deterministic gate adds minimal latency (`[FILL FROM results.json: arms.intentlock.latency_ms_median]` ms median) without extra LLM cost.
- **Speaker note**: Highlight why clear explanations in Indian languages and low overhead matter for real consumer and enterprise adoption.
- **Visual / Screenshot**: `web/src/components/DecisionCard.tsx` (Hindi and Bengali `BLOCK` explanations in Demo).

## Slide 10 — Roadmap & Team
- **Title**: Next Steps and Team Credits
- **Bullets**:
  - Expand contract templates for multi-step calendar, drive, and workflow automation tools.
  - Add native-speaker review of `hi` and `bn` templates and expand multilingual held-out attacks.
  - Built by `[NAME]`, `[NAME]`, and `[NAME]`; inspired by CaMeL (Debenedetti et al., arXiv 2503.18813).
- **Speaker note**: Close with next engineering milestones and thank the team and organizers.
- **Visual / Screenshot**: `README.md` or `docs/architecture.md`.
