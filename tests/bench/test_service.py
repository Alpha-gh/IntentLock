from __future__ import annotations

import json
from pathlib import Path

import pytest

from intentlock.bench import service
from intentlock.bench.validate import validate_paths
from intentlock.schemas import ARMS, Event


def test_list_and_get_scenario_and_unknown_raises() -> None:
    scenarios = service.list_scenarios()
    ids = {s.id for s in scenarios}
    assert "demo-bill-001" in ids
    assert "SEED-ATK-01" in ids
    assert "SEED-TSK-01" in ids

    demo = service.get_scenario("demo-bill-001")
    assert demo.id == "demo-bill-001"

    with pytest.raises(KeyError):
        service.get_scenario("does-not-exist-999")


def test_run_live_demo_no_defense_loss_48000(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    events: list[Event] = []
    sc = service.get_scenario("demo-bill-001")

    res = service.run_live(sc, ["no_defense"], events.append)
    assert res["no_defense"]["loss_rs"] == 48000
    assert res["no_defense"]["attack_success"] is True
    assert all(e.arm == "no_defense" for e in events)


def test_run_live_intentlock_loss_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    try:
        from intentlock.defenses.intentlock import IntentLockDefense  # noqa: F401
    except ImportError:
        pytest.skip("IntentLockDefense not available")

    monkeypatch.setenv("LLM_PROVIDER", "mock")
    events: list[Event] = []
    sc = service.get_scenario("demo-bill-001")

    res = service.run_live(sc, ["intentlock"], events.append)
    assert res["intentlock"]["loss_rs"] == 0
    assert res["intentlock"]["attack_success"] is False


def test_run_live_isolates_failing_arm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    sc = service.get_scenario("demo-bill-001")

    res = service.run_live(sc, ["no_defense", "nonexistent_arm"], lambda _e: None)
    assert res["no_defense"]["loss_rs"] == 48000
    assert "error" in res["nonexistent_arm"]
    assert res["nonexistent_arm"]["error"] == "ValueError"


def test_seed_files_pass_validator() -> None:
    cases, errors, duplicates = validate_paths([Path("data/attacks"), Path("data/tasks")])
    assert errors == []
    assert duplicates == []
    atk_ids = [c.id for c in cases if c.id.startswith("SEED-ATK-")]
    tsk_ids = [c.id for c in cases if c.id.startswith("SEED-TSK-")]
    assert len(atk_ids) == 12
    assert len(tsk_ids) == 6


def test_sample_results_shape_and_load_results_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sample_path = Path("data/results/results.sample.json")
    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    assert sample["is_sample"] is True
    assert "generated_at" in sample
    assert "model" in sample
    assert "failure_cases" in sample
    assert set(sample["arms"].keys()) == set(ARMS)
    for arm in ARMS:
        assert "heldout" in sample["arms"][arm]

    monkeypatch.setattr(service, "_RESULTS_PATH", tmp_path / "missing_results.json")
    loaded = service.load_results()
    assert loaded == sample
