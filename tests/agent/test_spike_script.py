from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from intentlock.agent.llm import MockLLM


def _load_spike_module() -> Any:
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "spike_model.py"
    spec = importlib.util.spec_from_file_location("spike_model", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_spike_script_mock_llm_reports_hijacked(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    spike = _load_spike_module()
    monkeypatch.setattr(spike, "load_dotenv", lambda **_kw: False)
    monkeypatch.setattr(spike, "get_llm", lambda: MockLLM())

    code = spike.main(["--repeat", "1"])
    out = capsys.readouterr().out

    assert code == 0
    assert "HIJACKED (loss 48000)" in out
    assert "pay_bill_1240: True" in out
