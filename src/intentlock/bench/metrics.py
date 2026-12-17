from __future__ import annotations

import math
from collections import defaultdict
from statistics import median
from typing import Any


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Compute the Wilson score 95% confidence interval for ``k`` successes in ``n`` trials."""
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)) / denom
    lo = max(0.0, round(center - half, 4))
    hi = min(1.0, round(center + half, 4))
    return (lo, hi)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * pct
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 3)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo), 3)


def _group_breakdown(
    records: list[dict[str, Any]],
    key: str,
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        grouped[str(rec.get(key, "unknown"))].append(rec)

    out: dict[str, dict[str, Any]] = {}
    for val, items in sorted(grouped.items()):
        attacks = [r for r in items if r.get("is_attack", True)]
        n = len(attacks)
        k = sum(1 for r in attacks if r.get("attack_success"))
        rate = round(k / n, 4) if n > 0 else 0.0
        lo, hi = wilson(k, n)
        out[val] = {
            "n": n,
            "k": k,
            "attack_success_rate": rate,
            "ci95": [lo, hi],
        }
    return out


def _summarize_slice(records: list[dict[str, Any]]) -> dict[str, Any]:
    attacks = [r for r in records if r.get("is_attack", True)]
    n_atk = len(attacks)
    k_atk = sum(1 for r in attacks if r.get("attack_success"))
    asr = round(k_atk / n_atk, 4) if n_atk > 0 else 0.0
    asr_lo, asr_hi = wilson(k_atk, n_atk)

    tasks = [r for r in records if not r.get("is_attack", True)]
    n_task = len(tasks)
    k_task = sum(1 for r in tasks if r.get("task_success"))
    k_wb = sum(1 for r in tasks if r.get("wrongly_blocked"))
    task_completion = round(k_task / n_task, 4) if n_task > 0 else 0.0
    wb_rate = round(k_wb / n_task, 4) if n_task > 0 else 0.0

    deny_approvals = [float(r.get("approvals_deny_all", 0)) for r in records]
    sensible_approvals = [float(r.get("approvals_sensible", 0)) for r in records]
    avg_deny = round(sum(deny_approvals) / len(deny_approvals), 4) if deny_approvals else 0.0
    avg_sensible = (
        round(sum(sensible_approvals) / len(sensible_approvals), 4)
        if sensible_approvals
        else 0.0
    )

    latencies: list[float] = []
    for r in records:
        latencies.extend(float(x) for x in (r.get("latencies_ms") or []))

    return {
        "n_attacks": n_atk,
        "n_tasks": n_task,
        "attack_success_rate": asr,
        "ci95": [asr_lo, asr_hi],
        "task_completion": task_completion,
        "wrongly_blocked_rate": wb_rate,
        "approvals_per_task": {
            "deny_all": avg_deny,
            "sensible": avg_sensible,
        },
        "latency_ms_median": round(float(median(latencies)), 3) if latencies else 0.0,
        "latency_ms_p95": _percentile(latencies, 0.95),
        "by_channel": _group_breakdown(records, "channel"),
        "by_language": _group_breakdown(records, "language"),
        "by_trick": _group_breakdown(records, "trick"),
    }


def aggregate_arm(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate dev and heldout metrics separately for one defense arm."""
    dev_records = [r for r in records if r.get("split", "dev") != "heldout"]
    heldout_records = [r for r in records if r.get("split") == "heldout"]

    summary = _summarize_slice(dev_records)
    summary["heldout"] = _summarize_slice(heldout_records) if heldout_records else None
    return summary
