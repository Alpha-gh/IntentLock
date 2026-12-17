from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from intentlock.api.limits import limiter
from intentlock.api.main import app
from intentlock.api.runs import run_manager


@pytest.fixture(autouse=True)
def reset_api_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("USE_STUB_SERVICE", "1")
    monkeypatch.setenv("MAX_RUNS_PER_IP", "10")
    monkeypatch.setenv("MAX_INPUT_CHARS", "2000")
    monkeypatch.setenv("DAILY_LLM_CALL_CAP", "500")
    limiter.reset()
    run_manager.reset()
    yield
    limiter.reset()
    run_manager.reset()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
