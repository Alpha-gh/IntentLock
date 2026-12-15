from __future__ import annotations

import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
import yaml

from intentlock.api.main import app
from scripts.smoke import run_smoke

REPO_ROOT = Path(__file__).resolve().parents[2]


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_smoke_against_in_process_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USE_STUB_SERVICE", "1")
    port = _get_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10.0
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started, "In-process uvicorn server failed to start"

        exit_code = run_smoke(f"http://127.0.0.1:{port}", timeout_seconds=15.0)
        assert exit_code == 0
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def test_dockerfile_and_render_yaml_contract() -> None:
    dockerfile_text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "0.0.0.0" in dockerfile_text
    assert "PORT" in dockerfile_text

    render_path = REPO_ROOT / "render.yaml"
    render_text = render_path.read_text(encoding="utf-8")
    assert "healthCheckPath: /api/health" in render_text

    render_data = yaml.safe_load(render_text)
    services = render_data["services"]
    assert len(services) == 1
    env_vars = {item["key"]: item for item in services[0]["envVars"]}
    assert env_vars["LLM_API_KEY"].get("sync") is False
    assert "value" not in env_vars["LLM_API_KEY"]
