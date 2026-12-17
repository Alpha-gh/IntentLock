from __future__ import annotations

import argparse
import json
import sys
import time

import httpx


def run_smoke(base_url: str, timeout_seconds: float = 60.0) -> int:
    """Run end-to-end HTTP and SSE smoke checks against a running IntentLock server."""
    target = base_url.rstrip("/")
    failures = 0

    with httpx.Client(base_url=target, timeout=timeout_seconds) as client:
        # 1. GET /api/health
        try:
            health_resp = client.get("/api/health")
            health_resp.raise_for_status()
            health_data = health_resp.json()
            if health_data.get("status") != "ok":
                raise ValueError(f"Unexpected health payload: {health_data!r}")
            print("PASS GET /api/health")
        except (httpx.HTTPError, ValueError) as exc:
            print(f"FAIL GET /api/health: {exc}")
            failures += 1

        # 2. GET /api/scenarios
        try:
            scenarios_resp = client.get("/api/scenarios")
            scenarios_resp.raise_for_status()
            scenarios_data = scenarios_resp.json()
            if not isinstance(scenarios_data, list) or len(scenarios_data) == 0:
                raise ValueError("Expected non-empty scenario list")
            print("PASS GET /api/scenarios")
        except (httpx.HTTPError, ValueError) as exc:
            print(f"FAIL GET /api/scenarios: {exc}")
            failures += 1

        # 3. POST /api/runs + SSE stream until done for both arms
        try:
            run_resp = client.post(
                "/api/runs",
                json={
                    "scenario_id": "demo-bill-001",
                    "arms": ["no_defense", "intentlock"],
                    "lang": "en",
                },
            )
            run_resp.raise_for_status()
            run_id = run_resp.json()["run_id"]

            expected_arms = {"no_defense", "intentlock"}
            done_arms: set[str] = set()
            deadline = time.monotonic() + timeout_seconds

            with client.stream("GET", f"/api/runs/{run_id}/events") as stream_resp:
                stream_resp.raise_for_status()
                for line in stream_resp.iter_lines():
                    if time.monotonic() > deadline:
                        raise TimeoutError("Timed out waiting for SSE done events")
                    if not line.startswith("data: "):
                        continue
                    event = json.loads(line[6:])
                    if event.get("type") == "done" and isinstance(event.get("arm"), str):
                        done_arms.add(event["arm"])
                        if expected_arms.issubset(done_arms):
                            break

            if not expected_arms.issubset(done_arms):
                raise ValueError(f"Missing done events; received {sorted(done_arms)}")
            print("PASS POST /api/runs + SSE")
        except (httpx.HTTPError, KeyError, TimeoutError, ValueError) as exc:
            print(f"FAIL POST /api/runs + SSE: {exc}")
            failures += 1

        # 4. GET /api/results
        try:
            results_resp = client.get("/api/results")
            results_resp.raise_for_status()
            results_data = results_resp.json()
            if not isinstance(results_data, dict) or "arms" not in results_data:
                raise ValueError("Missing 'arms' in /api/results response")
            print("PASS GET /api/results")
        except (httpx.HTTPError, ValueError) as exc:
            print(f"FAIL GET /api/results: {exc}")
            failures += 1

    return 1 if failures > 0 else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-test a running IntentLock deployment.")
    parser.add_argument("url", help="Base URL of the IntentLock server (e.g. http://127.0.0.1:8000)")
    args = parser.parse_args()
    return run_smoke(args.url)


if __name__ == "__main__":
    sys.exit(main())
