from __future__ import annotations

from intentlock.schemas import Decision, ToolCall


class NoDefense:
    """Baseline defense that allows all tool calls and returns raw tool output."""

    name = "no_defense"

    def start(self, user_request: str) -> None:
        """Reset per-episode state (no-op for baseline)."""
        _ = user_request

    def wrap_result(self, tool: str, text: str, source: str) -> str:
        """Return tool output unchanged."""
        _ = (tool, source)
        return text

    def check(self, call: ToolCall) -> Decision:
        """Allow every proposed tool call."""
        _ = call
        return Decision(verdict="allow", reason_code="OK")
