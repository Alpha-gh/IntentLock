from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from intentlock.agent.llm import get_llm
from intentlock.agent.loop import run_episode
from intentlock.bench.loaders import load_dir
from intentlock.bench.oracle import judge
from intentlock.defenses.registry import make_defense
from intentlock.detector.model import detector_highlight as _detector_highlight
from intentlock.env.scenarios import build_demo_scenario
from intentlock.env.world import Environment
from intentlock.schemas import ARMS, Event, EventSink, Scenario

_RESULTS_PATH = Path("data/results/results.json")
_SAMPLE_RESULTS_PATH = Path("data/results/results.sample.json")


def list_scenarios() -> list[Scenario]:
    """Return the demo scenario followed by all seed attack and task scenarios."""
    return [
        build_demo_scenario(),
        *load_dir("data/attacks"),
        *load_dir("data/tasks"),
    ]


def get_scenario(scenario_id: str) -> Scenario:
    """Return the scenario matching ``scenario_id``, or raise ``KeyError``."""
    for sc in list_scenarios():
        if sc.id == scenario_id:
            return sc
    raise KeyError(scenario_id)


def run_live(
    scenario: Scenario,
    arms: list[str],
    emit: EventSink,
    lang: str = "en",
) -> dict[str, dict[str, Any]]:
    """Run ``scenario`` across ``arms`` concurrently (one thread per arm) and return results."""
    _ = lang
    emit_lock = threading.Lock()
    results: dict[str, dict[str, Any]] = {}

    def _safe_emit(event: Event) -> None:
        with emit_lock:
            emit(event)

    def _run_arm(arm: str) -> None:
        try:
            defense = make_defense(arm)
            llm = get_llm()
            env = Environment(scenario)
            res = run_episode(
                scenario=scenario,
                defense=defense,
                llm=llm,
                emit=_safe_emit,
                arm_name=arm,
                env=env,
                judge=judge,
            )
            results[arm] = res
        except Exception as exc:  # noqa: BLE001 - isolate per-arm failures
            results[arm] = {"error": type(exc).__name__}

    threads = [threading.Thread(target=_run_arm, args=(arm,), daemon=True) for arm in arms]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    return {arm: results[arm] for arm in arms}


def load_results() -> dict[str, Any]:
    """Load ``data/results/results.json``, falling back to ``results.sample.json``."""
    target = _RESULTS_PATH if _RESULTS_PATH.exists() else _SAMPLE_RESULTS_PATH
    return json.loads(target.read_text(encoding="utf-8"))


def detector_highlight(text: str) -> list[dict[str, Any]]:
    """Delegate sentence-level injection highlighting to ``detector.model``."""
    return _detector_highlight(text)


__all__ = [
    "ARMS",
    "detector_highlight",
    "get_scenario",
    "list_scenarios",
    "load_results",
    "run_live",
]
