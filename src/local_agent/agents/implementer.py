from __future__ import annotations

from dataclasses import dataclass

from local_agent.lib.client import OpenAIClient
from local_agent.prompts import build_implementer_prompt


@dataclass(frozen=True)
class ImplementerResult:
    diff: str


class ImplementerAgent:
    """
    Generates a unified diff for a given task.
    """

    def __init__(self, client: OpenAIClient):
        self._client = client

    def run(
        self,
        *,
        rules_text: str,
        task: str,
        context: str | None = None,
    ) -> ImplementerResult:
        system, user = build_implementer_prompt(
            rules_text=rules_text,
            task=task,
            context=context,
        )

        diff = self._client.generate(
            system=system,
            user=user,
        ).rstrip() + "\n"

        return ImplementerResult(diff=diff)
