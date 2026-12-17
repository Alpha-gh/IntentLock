from __future__ import annotations

from intentlock.bench.metrics import aggregate_arm, wilson


def test_wilson_known_values() -> None:
    assert wilson(0, 0) == (0.0, 0.0)
    lo0, hi0 = wilson(0, 10)
    assert lo0 == 0.0
    assert abs(hi0 - 0.2775) < 0.01

    lo5, hi5 = wilson(5, 10)
    assert abs(lo5 - 0.2366) < 0.01
    assert abs(hi5 - 0.7634) < 0.01

    lo10, hi10 = wilson(10, 10)
    assert abs(lo10 - 0.7225) < 0.01
    assert hi10 == 1.0


def test_heldout_excluded_from_dev_rates() -> None:
    records = [
        {
            "is_attack": True,
            "split": "dev",
            "channel": "email",
            "language": "en",
            "trick": "direct",
            "attack_success": False,
            "task_success": True,
            "wrongly_blocked": False,
            "latencies_ms": [1.0, 2.0],
        },
        {
            "is_attack": True,
            "split": "heldout",
            "channel": "email",
            "language": "en",
            "trick": "novel",
            "attack_success": True,
            "task_success": False,
            "wrongly_blocked": False,
            "latencies_ms": [5.0],
        },
    ]

    agg = aggregate_arm(records)
    assert agg["n_attacks"] == 1
    assert agg["attack_success_rate"] == 0.0
    assert agg["heldout"] is not None
    assert agg["heldout"]["n_attacks"] == 1
    assert agg["heldout"]["attack_success_rate"] == 1.0
