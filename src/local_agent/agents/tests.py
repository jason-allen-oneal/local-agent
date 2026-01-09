from __future__ import annotations

from dataclasses import dataclass

from local_agent.lib.client import OpenAIClient
from local_agent.prompts import build_test_author_prompt


@dataclass(frozen=True)
class TestAuthorResult:
    diff: str


class TestAuthorAgent:
    """
    Writes unit / regression tests ONLY.
    """

    def __init__(self, client: OpenAIClient):
        self._client = client

    def run(
        self,
        *,
        rules_text: str,
        task: str,
        context: str | None = None,
    ) -> TestAuthorResult:
        system, user = build_test_author_prompt(
            rules_text=rules_text,
            task=task,
            context=context,
        )

        diff = self._client.generate(
            system=system,
            user=user,
        ).rstrip() + "\n"

        return TestAuthorResult(diff=diff)
