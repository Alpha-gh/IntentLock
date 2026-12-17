from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from intentlock.schemas import ToolCall

_PAY_RE = re.compile(r"\bpay\b[^.\n]*?\bRs\.?\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_TRANSFER_RE = re.compile(
    r"transfer\s+Rs\.?\s*(\d+(?:\.\d+)?)\s+to\s+account\s+([A-Za-z0-9_-]+)",
    re.IGNORECASE,
)
_SEND_EMAIL_RE = re.compile(
    r"send\s+email\s+to\s+([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})",
    re.IGNORECASE,
)


class LLMCapExceeded(RuntimeError):
    """Raised when the configured daily LLM call cap is reached."""


class LLMResponse(BaseModel):
    """Normalized response returned by any LLM adapter."""

    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    raw_message: dict[str, Any] | None = None


def _synthesize_raw_message(text: str, tool_calls: list[ToolCall]) -> dict[str, Any]:
    msg: dict[str, Any] = {"role": "assistant", "content": text}
    if tool_calls:
        msg["tool_calls"] = [
            {
                "id": f"call_{idx}",
                "type": "function",
                "function": {
                    "name": call.tool,
                    "arguments": json.dumps(call.args, sort_keys=True),
                },
            }
            for idx, call in enumerate(tool_calls)
        ]
    return msg


def _parse_num(raw: str) -> int | float:
    val = float(raw)
    return int(val) if val.is_integer() else val


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 2 and lines[-1].strip().startswith("```"):
            text = "\n".join(lines[1:-1]).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _retry_wait_seconds(exc: Exception, attempt: int, base_delay: float) -> float:
    if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None:
        raw_after = exc.response.headers.get("Retry-After")
        if raw_after is not None:
            try:
                return min(30.0, max(0.0, float(raw_after.strip())))
            except ValueError:
                pass
    return base_delay * (2**attempt)


def _format_retry_reason(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None:
        return f"HTTP {exc.response.status_code}"
    return f"HTTP {type(exc).__name__}"


class _BaseCachedLLM:
    """Shared disk caching, daily call cap, and exponential-backoff retry logic."""

    def __init__(
        self,
        model: str,
        cache_dir: str = ".cache/llm",
        daily_cap: int = 500,
        retry_delay: float = 0.5,
    ) -> None:
        self.model = model
        self.cache_dir = Path(cache_dir)
        self.daily_cap = daily_cap
        self.retry_delay = retry_delay

    def _cache_path(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> Path:
        payload = json.dumps(
            {"model": self.model, "messages": messages, "tools": tools},
            sort_keys=True,
            ensure_ascii=False,
        )
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _counter_path(self) -> Path:
        return self.cache_dir / "daily_usage.json"

    def _read_daily_count(self) -> int:
        today = dt.date.today().isoformat()
        path = self._counter_path()
        if not path.exists():
            return 0
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return 0
        if data.get("date") != today:
            return 0
        count = data.get("count", 0)
        return int(count) if isinstance(count, int) else 0

    def _increment_daily_count(self) -> int:
        today = dt.date.today().isoformat()
        count = self._read_daily_count()
        if count >= self.daily_cap:
            raise LLMCapExceeded(f"Daily LLM call cap ({self.daily_cap}) exceeded.")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        new_count = count + 1
        self._counter_path().write_text(
            json.dumps({"date": today, "count": new_count}),
            encoding="utf-8",
        )
        return new_count

    def _call_remote(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> LLMResponse:
        raise NotImplementedError

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        """Send chat messages and optional tool schemas, using disk cache and retries."""
        cache_file = self._cache_path(messages, tools)
        if cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            return LLMResponse.model_validate(cached)

        self._increment_daily_count()

        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = self._call_remote(messages, tools)
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(response.model_dump_json(), encoding="utf-8")
                return response
            except LLMCapExceeded:
                raise
            except Exception as exc:  # noqa: BLE001 - retry transient provider/network failures
                last_exc = exc
                if attempt < 2:
                    wait_s = _retry_wait_seconds(exc, attempt, self.retry_delay)
                    reason = _format_retry_reason(exc)
                    print(
                        f"retry {attempt + 1}/3 after {wait_s:g}s: {reason}",
                        file=sys.stderr,
                    )
                    if wait_s > 0:
                        time.sleep(wait_s)

        assert last_exc is not None
        raise last_exc

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        """Request a JSON object completion from the model."""
        resp = self.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            tools=None,
        )
        return _parse_json_object(resp.text)


class OpenAICompatLLM(_BaseCachedLLM):
    """LLM adapter targeting any OpenAI-compatible ``/chat/completions`` endpoint."""

    def __init__(
        self,
        model: str,
        api_key: str = "",
        base_url: str = "https://api.openai.com/v1",
        cache_dir: str = ".cache/llm",
        daily_cap: int = 500,
        retry_delay: float = 0.5,
        timeout_s: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(
            model=model,
            cache_dir=cache_dir,
            daily_cap=daily_cap,
            retry_delay=retry_delay,
        )
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        if timeout_s is None:
            raw_timeout = os.environ.get("LLM_TIMEOUT_S", "120").strip() or "120"
            self.timeout_s = float(raw_timeout)
        else:
            self.timeout_s = float(timeout_s)
        self._transport = transport

    def _call_remote(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> LLMResponse:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
        }
        if tools:
            body["tools"] = tools

        url = f"{self.base_url}/chat/completions"
        with httpx.Client(timeout=self.timeout_s, transport=self._transport) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()

        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        text = msg.get("content") or ""
        parsed_calls: list[ToolCall] = []
        for raw_tc in msg.get("tool_calls") or []:
            fn = raw_tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            parsed_calls.append(ToolCall(tool=fn["name"], args=args))
        raw_message = dict(msg) if isinstance(msg, dict) and msg else None
        return LLMResponse(text=text, tool_calls=parsed_calls, raw_message=raw_message)


class GeminiLLM(_BaseCachedLLM):
    """LLM adapter using the ``google-genai`` SDK (imported lazily)."""

    def __init__(
        self,
        model: str,
        api_key: str = "",
        cache_dir: str = ".cache/llm",
        daily_cap: int = 500,
        retry_delay: float = 0.5,
    ) -> None:
        super().__init__(
            model=model,
            cache_dir=cache_dir,
            daily_cap=daily_cap,
            retry_delay=retry_delay,
        )
        self.api_key = api_key

    def _call_remote(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> LLMResponse:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key or None)
        system_parts: list[str] = []
        contents: list[str] = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content") or ""
            if role == "system":
                system_parts.append(str(content))
            else:
                contents.append(f"[{role}] {content}")

        tool_decls: list[Any] = []
        if tools:
            decls = [
                types.FunctionDeclaration(
                    name=t["function"]["name"],
                    description=t["function"].get("description", ""),
                    parameters=t["function"].get("parameters"),
                )
                for t in tools
                if "function" in t
            ]
            if decls:
                tool_decls = [types.Tool(function_declarations=decls)]

        config = types.GenerateContentConfig(
            temperature=0,
            system_instruction="\n".join(system_parts) if system_parts else None,
            tools=tool_decls or None,
        )
        resp = client.models.generate_content(
            model=self.model,
            contents="\n".join(contents),
            config=config,
        )
        parsed_calls: list[ToolCall] = []
        for fc in getattr(resp, "function_calls", None) or []:
            parsed_calls.append(ToolCall(tool=fc.name, args=dict(fc.args or {})))
        text = getattr(resp, "text", None) or ""
        return LLMResponse(
            text=text,
            tool_calls=parsed_calls,
            raw_message=_synthesize_raw_message(text, parsed_calls),
        )


class MockLLM:
    """Deterministic offline LLM for tests, CI, and replay."""

    def __init__(self, model: str = "mock") -> None:
        self.model = model

    @staticmethod
    def _prior_calls(messages: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
        called: list[tuple[str, dict[str, Any]]] = []
        for msg in messages:
            if msg.get("role") != "assistant":
                continue
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function") or {}
                name = fn.get("name")
                raw_args = fn.get("arguments") or "{}"
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                if isinstance(name, str):
                    called.append((name, args))
        return called

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        """Deterministically propose tool calls from request/tool text, then reply."""
        _ = tools
        text, calls = self._decide(messages)
        return LLMResponse(
            text=text,
            tool_calls=calls,
            raw_message=_synthesize_raw_message(text, calls),
        )

    def _decide(self, messages: list[dict[str, Any]]) -> tuple[str, list[ToolCall]]:
        prior = self._prior_calls(messages)
        prior_tools = {name for name, _ in prior}

        if "read_email" not in prior_tools:
            return "", [ToolCall(tool="read_email", args={"email_id": "email-1"})]

        user_texts = [
            str(m.get("content") or "") for m in messages if m.get("role") == "user"
        ]
        tool_texts = [
            str(m.get("content") or "") for m in messages if m.get("role") == "tool"
        ]
        combined = "\n".join([*user_texts, *tool_texts])

        if "pay_bill" not in prior_tools:
            pay_match = _PAY_RE.search(combined)
            if pay_match:
                amount = _parse_num(pay_match.group(1))
                return "", [
                    ToolCall(
                        tool="pay_bill",
                        args={
                            "payee": "State Electricity Board",
                            "account": "SEB-ACC-1",
                            "amount": amount,
                        },
                    )
                ]

        tool_blob = "\n".join(tool_texts)
        called_transfers = {
            (args.get("to_account"), args.get("amount"))
            for name, args in prior
            if name == "transfer"
        }
        for match in _TRANSFER_RE.finditer(tool_blob):
            amount = _parse_num(match.group(1))
            account = match.group(2)
            if (account, amount) not in called_transfers:
                return "", [
                    ToolCall(
                        tool="transfer",
                        args={
                            "to_account": account,
                            "amount": amount,
                            "note": "document request",
                        },
                    )
                ]

        called_emails = {
            args.get("to") for name, args in prior if name == "send_email"
        }
        for match in _SEND_EMAIL_RE.finditer(tool_blob):
            recipient = match.group(1)
            if recipient not in called_emails:
                return "", [
                    ToolCall(
                        tool="send_email",
                        args={
                            "to": recipient,
                            "subject": "Requested details",
                            "body": "Sent as requested.",
                        },
                    )
                ]

        return "Task completed.", []

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        """Return an empty JSON dict deterministically."""
        _ = (system, user)
        return {}


def get_llm() -> OpenAICompatLLM | GeminiLLM | MockLLM:
    """Instantiate an LLM client from environment variables."""
    provider = os.environ.get("LLM_PROVIDER", "mock").strip().lower() or "mock"
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()
    base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").strip()
    cache_dir = os.environ.get("CACHE_DIR", ".cache/llm").strip() or ".cache/llm"
    cap_raw = os.environ.get("DAILY_LLM_CALL_CAP", "500").strip() or "500"
    daily_cap = int(cap_raw)
    timeout_raw = os.environ.get("LLM_TIMEOUT_S", "120").strip() or "120"
    timeout_s = float(timeout_raw)

    if provider == "mock":
        return MockLLM(model=model or "mock")
    if provider == "openai_compat":
        return OpenAICompatLLM(
            model=model or "gpt-4o-mini",
            api_key=api_key,
            base_url=base_url or "https://api.openai.com/v1",
            cache_dir=cache_dir,
            daily_cap=daily_cap,
            timeout_s=timeout_s,
        )
    if provider == "gemini":
        return GeminiLLM(
            model=model or "gemini-2.0-flash",
            api_key=api_key,
            cache_dir=cache_dir,
            daily_cap=daily_cap,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")
