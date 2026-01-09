from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from local_agent.lib.client import OpenAIClient
from local_agent.prompts import build_orchestrator_prompt


Decision = Literal["continue", "retry", "replan", "abort"]
NextStep = Literal["write_tests", "implement", "review", "verify", "finalize"]


@dataclass(frozen=True)
class OrchestratorDecision:
    decision: Decision
    next_step: NextStep
    reason: str
    notes: str


class OrchestratorAgent:
    """
    Flow-control only. Produces JSON decisions.
    """

    def __init__(self, client: OpenAIClient):
        self._client = client

    def decide(
        self,
        *,
        rules_text: str,
        user_task: str,
        attempt: int,
        max_attempts: int,
        planner_json: dict,
        reviewer_json: dict | None,
        verifier_json: dict | None,
        last_actions: list[str],
    ) -> OrchestratorDecision:
        system, user = build_orchestrator_prompt(
            rules_text=rules_text,
            user_task=user_task,
            attempt=attempt,
            max_attempts=max_attempts,
            planner_json=planner_json,
            reviewer_json=reviewer_json,
            verifier_json=verifier_json,
            last_actions=last_actions,
        )

        raw = self._client.generate(system=system, user=user).strip()

        try:
            data = json.loads(raw)
        except Exception as e:
            raise RuntimeError(f"Orchestrator returned non-JSON: {e}: {raw[:500]!r}")

        decision = data.get("decision")
        next_step = data.get("next_step")
        reason = data.get("reason", "")
        notes = data.get("notes", "")

        if decision not in ("continue", "retry", "replan", "abort"):
            raise RuntimeError(f"Invalid orchestrator decision: {decision!r}")

        if next_step not in ("write_tests", "implement", "review", "verify", "finalize"):
            raise RuntimeError(f"Invalid orchestrator next_step: {next_step!r}")

        if not isinstance(reason, str) or not reason.strip():
            raise RuntimeError("Orchestrator reason must be a non-empty string")

        if not isinstance(notes, str):
            raise RuntimeError("Orchestrator notes must be a string")

        return OrchestratorDecision(
            decision=decision,
            next_step=next_step,
            reason=reason.strip(),
            notes=notes.strip(),
        )
