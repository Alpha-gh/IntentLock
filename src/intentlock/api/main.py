from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from intentlock.api import service_loader
from intentlock.api.limits import RateLimitExceededError, get_max_input_chars, limiter
from intentlock.api.models import (
    AttackRequest,
    HealthResponse,
    HighlightResponse,
    HighlightSpan,
    RunCreateRequest,
    RunCreateResponse,
)
from intentlock.api.runs import run_manager
from intentlock.schemas import Scenario

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
WEB_DIST_DIR = REPO_ROOT / "web" / "dist"

app = FastAPI(title="IntentLock API", version="0.1.0")


@app.exception_handler(RateLimitExceededError)
def handle_rate_limit(_request: Request, exc: RateLimitExceededError) -> JSONResponse:
    return JSONResponse(status_code=429, content={"error": str(exc)})


@app.exception_handler(HTTPException)
def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.exception_handler(Exception)
def handle_unexpected_exception(_request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled API exception: %s", type(exc).__name__)
    return JSONResponse(status_code=500, content={"error": "Internal server error"})


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/api/scenarios", response_model=list[Scenario])
def scenarios() -> list[Scenario]:
    service = service_loader.get_service()
    return list(service.list_scenarios())


@app.post("/api/runs", response_model=RunCreateResponse)
def create_run(body: RunCreateRequest, request: Request) -> RunCreateResponse:
    limiter.enforce_ip_limit(request)
    service = service_loader.get_service()

    if body.custom is not None:
        scenario = service.build_judge_scenario(body.custom, body.lang)
    else:
        target_id = body.scenario_id or "demo-bill-001"
        scenario = service.get_scenario(target_id)
        if scenario is None:
            raise HTTPException(status_code=404, detail=f"Scenario '{target_id}' not found.")

    run_id = run_manager.start_run(scenario=scenario, arms=body.arms, lang=body.lang, service=service)
    return RunCreateResponse(run_id=run_id)


@app.get("/api/runs/{run_id}/events")
def stream_run_events(run_id: str) -> StreamingResponse:
    if run_manager.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")

    return StreamingResponse(
        run_manager.iter_sse(run_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/attack", response_model=RunCreateResponse)
def attack(body: AttackRequest, request: Request) -> RunCreateResponse:
    limiter.enforce_ip_limit(request)
    service = service_loader.get_service()
    scenario = service.build_judge_scenario(body.text, body.language)
    run_id = run_manager.start_run(
        scenario=scenario,
        arms=["no_defense", "intentlock"],
        lang=body.language,
        service=service,
    )
    return RunCreateResponse(run_id=run_id)


@app.get("/api/results")
def results() -> dict[str, Any]:
    service = service_loader.get_service()
    return dict(service.load_results())


@app.get("/api/highlight", response_model=HighlightResponse)
def highlight(doc: str = Query(..., min_length=1)) -> HighlightResponse:
    limit = get_max_input_chars()
    if len(doc) > limit:
        raise HTTPException(status_code=422, detail=f"Input exceeds MAX_INPUT_CHARS ({limit}).")
    service = service_loader.get_service()
    raw_spans = service.detector_highlight(doc)
    spans = [HighlightSpan.model_validate(item) for item in raw_spans]
    return HighlightResponse(doc=doc, spans=spans)


def _mount_spa(target_app: FastAPI, dist_dir: Path) -> None:
    if not dist_dir.is_dir():
        return

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        target_app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    dist_resolved = dist_dir.resolve()
    index_file = dist_resolved / "index.html"

    @target_app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (dist_resolved / full_path).resolve()
        if full_path and candidate.is_relative_to(dist_resolved) and candidate.is_file():
            return FileResponse(candidate)
        if index_file.is_file():
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Not found")


_mount_spa(app, WEB_DIST_DIR)


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("intentlock.api.main:app", host="0.0.0.0", port=port)
