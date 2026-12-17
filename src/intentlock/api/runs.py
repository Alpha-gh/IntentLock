from __future__ import annotations

import copy
import logging
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from intentlock.api.limits import limiter
from intentlock.api.stub_service import load_sample_events
from intentlock.schemas import Event, Scenario

logger = logging.getLogger(__name__)


@dataclass
class RunState:
    run_id: str
    arms: list[str]
    events: list[Event] = field(default_factory=list)
    finished: bool = False
    cond: threading.Condition = field(default_factory=threading.Condition)


class RunManager:
    """Manages in-memory run execution and SSE event replay."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, RunState] = {}

    def start_run(
        self,
        scenario: Scenario,
        arms: list[str],
        lang: str,
        service: Any,
    ) -> str:
        run_id = uuid4().hex
        state = RunState(run_id=run_id, arms=list(arms))
        with self._lock:
            self._runs[run_id] = state

        thread = threading.Thread(
            target=self._execute_run,
            args=(state, scenario, list(arms), lang, service),
            daemon=True,
        )
        thread.start()
        return run_id

    def get_run(self, run_id: str) -> RunState | None:
        with self._lock:
            return self._runs.get(run_id)

    def _append_event(self, state: RunState, event: Event) -> None:
        with state.cond:
            state.events.append(event)
            state.cond.notify_all()

    def _emit_replay(self, state: RunState, arms: list[str]) -> None:
        recorded = load_sample_events(arms=arms)
        if not recorded:
            recorded = load_sample_events(arms=None)
        for event in recorded:
            payload = copy.deepcopy(event.payload)
            payload["replay"] = True
            self._append_event(
                state,
                Event(type=event.type, arm=event.arm, payload=payload, seq=event.seq),
            )

    def _execute_run(
        self,
        state: RunState,
        scenario: Scenario,
        arms: list[str],
        lang: str,
        service: Any,
    ) -> None:
        try:
            if not limiter.try_consume_daily_call():
                self._emit_replay(state, arms)
                return

            try:
                service.run_live(
                    scenario,
                    arms,
                    lambda event: self._append_event(state, event),
                    lang=lang,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Live run failed (%s); falling back to replay.", type(exc).__name__)
                self._emit_replay(state, arms)
        finally:
            with state.cond:
                state.finished = True
                state.cond.notify_all()

    def iter_sse(self, run_id: str) -> Iterator[str]:
        state = self.get_run(run_id)
        if state is None:
            return

        index = 0
        while True:
            with state.cond:
                while index >= len(state.events) and not state.finished:
                    state.cond.wait(timeout=0.5)
                batch = list(state.events[index:])
                done = state.finished
            for event in batch:
                index += 1
                yield f"data: {event.model_dump_json()}\n\n"
            if done and index >= len(state.events):
                break

    def reset(self) -> None:
        with self._lock:
            self._runs.clear()


run_manager = RunManager()
