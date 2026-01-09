from __future__ import annotations

import json
from dataclasses import dataclass

from local_agent.lib.client import OpenAIClient
from local_agent.prompts import build_planner_prompt


@dataclass(frozen=True)
class Plan:
    scope: list[str]
    test_targets: list[str]
    invariants: list[str]
    risks: list[str]
    notes: str


class PlannerAgent:
    """
    Produces a bounded execution plan.
    """

    def __init__(self, client: OpenAIClient):
        self._client = client

    def run(
        self,
        *,
        rules_text: str,
        task: str,
        repo_summary: str | None = None,
    ) -> Plan:
        system, user = build_planner_prompt(
            rules_text=rules_text,
            task=task,
            repo_summary=repo_summary,
        )

        raw = self._client.generate(
            system=system,
            user=user,
        ).strip()

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise RuntimeError("Planner did not return valid JSON") from e

        return Plan(
            scope=list(data.get("scope", [])),
            test_targets=list(data.get("test_targets", [])),
            invariants=list(data.get("invariants", [])),
            risks=list(data.get("risks", [])),
            notes=str(data.get("notes", "")),
        )
