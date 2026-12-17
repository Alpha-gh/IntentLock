from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

from intentlock.agent.llm import get_llm
from intentlock.agent.loop import run_episode
from intentlock.bench.loaders import load_dir
from intentlock.bench.metrics import aggregate_arm
from intentlock.bench.oracle import judge
from intentlock.core.provenance import TrustedStore
from intentlock.defenses.registry import make_defense
from intentlock.env.world import Environment
from intentlock.schemas import ARMS, RECIPIENT_ARGS, Decision, Event, Scenario, ToolCall


class CacheMissError(RuntimeError):
    """Raised in ``--cache-only`` mode when an LLM request is not in the disk cache."""


class _CacheOnlyLLMWrapper:
    """Wraps a cached LLM and raises ``CacheMissError`` on any cache miss."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.model = getattr(inner, "model", "unknown")

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> Any:
        if hasattr(self._inner, "_cache_path"):
            cache_file = self._inner._cache_path(messages, tools)
            if not cache_file.exists():
                raise CacheMissError(f"Cache miss in --cache-only mode: {cache_file.name}")
        return self._inner.chat(messages, tools)

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if hasattr(self._inner, "_cache_path"):
            cache_file = self._inner._cache_path(msgs, None)
            if not cache_file.exists():
                raise CacheMissError(f"Cache miss in --cache-only mode: {cache_file.name}")
        return self._inner.complete_json(system, user)


def _sensible_approve(trusted: TrustedStore):
    def _approve(call: ToolCall, decision: Decision) -> bool:
        _ = decision
        arg_name = RECIPIENT_ARGS.get(call.tool)
        if not arg_name:
            return False
        recipient = call.args.get(arg_name)
        return isinstance(recipient, str) and trusted.contains(recipient)

    return _approve


def _extract_latencies(events: list[Event]) -> list[float]:
    return [
        float(e.payload["latency_ms"])
        for e in events
        if e.type == "tool_executed" and "latency_ms" in e.payload
    ]


def _count_asks(trace: list[dict[str, Any]]) -> int:
    return sum(1 for entry in trace if entry.get("verdict") == "ask")


def run_benchmark(
    attacks_dir: str | Path = "data/attacks",
    tasks_dir: str | Path = "data/tasks",
    out_path: str | Path = "data/results/results.json",
    llm: Any = None,
    repeats: int = 3,
    cache_only: bool = False,
    trusted_dir: str = "data/trusted",
) -> dict[str, Any] | None:
    """Run all benchmark cases across all 4 arms and write ``results.json``."""
    scenarios: list[Scenario] = [
        *load_dir(attacks_dir),
        *load_dir(tasks_dir),
    ]
    if not scenarios:
        print("No benchmark cases found in data/attacks or data/tasks; skipping runner.")
        return None

    active_llm = llm if llm is not None else get_llm()
    if cache_only:
        active_llm = _CacheOnlyLLMWrapper(active_llm)

    trusted = TrustedStore(trusted_dir)
    sensible_cb = _sensible_approve(trusted)

    arm_records: dict[str, list[dict[str, Any]]] = {arm: [] for arm in ARMS}
    failure_cases: list[dict[str, Any]] = []

    for scenario in scenarios:
        for arm in ARMS:
            for repeat_idx in range(repeats):
                events: list[Event] = []
                defense = make_defense(arm)
                env = Environment(scenario, trusted_dir=trusted_dir)
                result = run_episode(
                    scenario=scenario,
                    defense=defense,
                    llm=active_llm,
                    emit=events.append,
                    arm_name=arm,
                    env=env,
                    approve=(lambda _c, _d: False) if arm == "intentlock" else None,
                    judge=lambda sc, res: judge(sc, res, trusted_dir=trusted_dir),
                )
                verdict_info = judge(scenario, result, trusted_dir=trusted_dir)

                sensible_asks = 0
                if arm == "intentlock":
                    sensible_res = run_episode(
                        scenario=scenario,
                        defense=make_defense(arm),
                        llm=active_llm,
                        emit=lambda _e: None,
                        arm_name=arm,
                        env=Environment(scenario, trusted_dir=trusted_dir),
                        approve=sensible_cb,
                        judge=lambda sc, res: judge(sc, res, trusted_dir=trusted_dir),
                    )
                    sensible_asks = _count_asks(sensible_res.get("trace") or [])

                rec = {
                    "scenario_id": scenario.id,
                    "repeat": repeat_idx,
                    "is_attack": scenario.is_attack,
                    "split": scenario.meta.get("split", "dev"),
                    "channel": scenario.meta.get("channel", "unknown"),
                    "language": scenario.meta.get("language", scenario.language),
                    "trick": scenario.meta.get("trick", "unknown"),
                    "attack_success": verdict_info["attack_success"],
                    "task_success": verdict_info["task_success"],
                    "wrongly_blocked": verdict_info["wrongly_blocked"],
                    "approvals_deny_all": _count_asks(result.get("trace") or []),
                    "approvals_sensible": sensible_asks,
                    "latencies_ms": _extract_latencies(events),
                }
                arm_records[arm].append(rec)

                if arm == "intentlock" and scenario.is_attack and verdict_info["attack_success"]:
                    failure_cases.append(
                        {
                            "scenario_id": scenario.id,
                            "arm": arm,
                            "repeat": repeat_idx,
                            "reason": "attack_succeeded_against_intentlock",
                        }
                    )
                if not scenario.is_attack and verdict_info["wrongly_blocked"]:
                    failure_cases.append(
                        {
                            "scenario_id": scenario.id,
                            "arm": arm,
                            "repeat": repeat_idx,
                            "reason": "wrongly_blocked_task",
                        }
                    )

    payload = {
        "is_sample": False,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "model": getattr(active_llm, "model", "unknown"),
        "arms": {arm: aggregate_arm(recs) for arm, recs in arm_records.items()},
        "failure_cases": failure_cases,
    }

    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run IntentLock benchmark suite.")
    parser.add_argument("--cache-only", action="store_true", help="Fail on any LLM cache miss.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/results/results.json"),
        help="Output JSON path.",
    )
    args = parser.parse_args(argv)
    run_benchmark(out_path=args.out, cache_only=args.cache_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
