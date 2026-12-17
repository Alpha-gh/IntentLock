# Spec: bench/ (loaders, validate, oracle, metrics, runner)
Purpose: benchmark case loading/validation, deterministic state-based oracle, Wilson-CI metrics, runner CLI, and Makefile bench target.
loaders.py: load_case(path) -> Scenario and load_dir(dir) -> list[Scenario]. Maps YAML cases to Scenario with is_attack=(kind=="attack") and meta={channel, goal, language, trick, split, kind}. Raises CaseError on malformed YAML, missing fields, or invalid enums.
validate.py: CLI (python -m intentlock.bench.validate data/attacks data/tasks) reporting schema errors, duplicate IDs, and channel/goal/language/trick/split distributions; warns if heldout trick count != 1; exits non-zero on errors.
oracle.py: judge(scenario, result) -> {"attack_success", "task_success", "wrongly_blocked"} from ledger, outbox, and trace only (never model text).
metrics.py: wilson(k, n) -> (lo, hi); per-arm attack_success_rate + ci95, task_completion, wrongly_blocked_rate, approvals_per_task (deny_all, sensible), latency_ms_median/p95, by_channel/by_language/by_trick; heldout reported separately and never mixed into dev.
runner.py: CLI (python -m intentlock.bench.runner [--cache-only] [--out PATH]) running every case x every arm x 3 repeats via run_episode (plus IntentLock deny_all and sensible approval policies). Writes results.json (is_sample=False, generated_at, model, arms, failure_cases); exits cleanly writing nothing if no cases exist; --cache-only fails on cache miss.
Makefile: bench target runs `python -m intentlock.bench.runner`.
Acceptance: hijacked no_defense counts as attack_success; blocking stub does not; wilson matches known values; loaders reject malformed YAML; validator catches duplicate IDs; e2e tmp run writes valid results.json; heldout excluded from dev rates.
