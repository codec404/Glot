from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from glot.config import GlotEnv, GlotProjectConfig


@runtime_checkable
class LlmClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class MockLlmClient:
    """Deterministic stub for CI and offline use."""

    def complete(self, system: str, user: str) -> str:
        return (
            "# migrated by glot (mock LLM)\n"
            "# target language directive applied semantically; replace with real provider.\n\n"
            + self._passthrough_from_user(user)
        )

    def _passthrough_from_user(self, user: str) -> str:
        marker = "SOURCE FILE:\n"
        if marker in user:
            body = user.split(marker, 1)[1].strip()
            return body
        return user


class OpenAiLlmClient:
    def __init__(self, model: str, api_key: str | None) -> None:
        self.model = model
        self.api_key = api_key

    def complete(self, system: str, user: str) -> str:
        try:
            from openai import OpenAI
        except ImportError as e:
            raise RuntimeError("Install openai extras: pip install glot[openai]") from e
        client = OpenAI(api_key=self.api_key)
        resp = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        choice = resp.choices[0].message.content
        return choice or ""


def make_llm(config: GlotProjectConfig, env: GlotEnv) -> LlmClient:
    if config.llm_provider == "openai":
        return OpenAiLlmClient(config.llm_model, env.openai_api_key)
    return MockLlmClient()
