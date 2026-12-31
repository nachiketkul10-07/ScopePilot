"""Fake LLMProvider strictly for automated tests (never imported by app code)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.ai.base import LLMCallRequest, LLMCallResponse

ScriptItem = str | Exception | Callable[[LLMCallRequest], str]


class FakeLLMProvider:
    """Scriptable LLMProvider that records every request for assertions."""

    provider_name = "fake_test"

    def __init__(self, script: list[ScriptItem]) -> None:
        self._script = list(script)
        self.calls: list[LLMCallRequest] = []

    def generate_structured(self, request: LLMCallRequest) -> LLMCallResponse:
        self.calls.append(request)
        if not self._script:
            raise AssertionError("FakeLLMProvider received more calls than scripted.")
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        raw_text = item(request) if callable(item) else item
        return LLMCallResponse(
            raw_text=raw_text,
            input_tokens=120,
            output_tokens=45,
            latency_ms=12,
            provider=self.provider_name,
            model=request.model,
        )


def make_json_script(*payloads: dict[str, Any]) -> list[ScriptItem]:
    import json

    return [json.dumps(payload) for payload in payloads]
