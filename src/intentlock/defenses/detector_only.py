from __future__ import annotations

from pathlib import Path

from intentlock.detector.model import detector_highlight
from intentlock.schemas import Decision, ToolCall


class DetectorOnly:
    """Baseline defense that removes documents flagged by the advisory detector."""

    name = "detector_only"

    def __init__(self, model_path: str | Path = "data/models/detector.joblib") -> None:
        self.model_path = Path(model_path)

    def start(self, user_request: str) -> None:
        """Reset per-episode state (no-op)."""
        _ = user_request

    def wrap_result(self, tool: str, text: str, source: str) -> str:
        """Replace tool output with a removal notice if any sentence is flagged."""
        _ = (tool, source)
        if detector_highlight(text, model_path=self.model_path):
            return "[removed: suspected injection]"
        return text

    def check(self, call: ToolCall) -> Decision:
        """Allow every proposed tool call."""
        _ = call
        return Decision(verdict="allow", reason_code="OK")
