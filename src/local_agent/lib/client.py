from __future__ import annotations

import os
from dataclasses import dataclass

from openai import OpenAI


@dataclass(frozen=True)
class OpenAIConfig:
    api_key: str
    model: str


def load_openai_config() -> OpenAIConfig:
    api_key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    model = (os.environ.get("OPENAI_MODEL") or "gpt-5-codex-mini").strip()
    return OpenAIConfig(api_key=api_key, model=model)


class OpenAIClient:
    """
    Thin, explicit wrapper around OpenAI Responses API.
    """

    def __init__(self, cfg: OpenAIConfig):
        self._client = OpenAI(api_key=cfg.api_key)
        self._model = cfg.model

    def ping(self) -> str:
        resp = self._client.responses.create(
            model=self._model,
            input="Respond with the single word: OK",
        )
        return (resp.output_text or "").strip()

    def generate(self, *, system: str, user: str) -> str:
        """
        Generate a single text response using system + user messages.
        """
        resp = self._client.responses.create(
            model=self._model,
            input=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )

        return resp.output_text or ""
