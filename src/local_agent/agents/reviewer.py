from __future__ import annotations

import json
from dataclasses import dataclass

from local_agent.lib.client import OpenAIClient
from local_agent.prompts import build_reviewer_prompt


@dataclass(frozen=True)
class ReviewIssue:
    severity: str
    file: str
    description: str
    reason: str


@dataclass(frozen=True)
class ReviewReport:
    issues: list[ReviewIssue]
    summary: str

    @property
    def has_high_severity(self) -> bool:
        return any(i.severity == "high" for i in self.issues)


class ReviewerAgent:
    """
    Read-only reviewer agent.
    """

    def __init__(self, client: OpenAIClient):
        self._client = client

    def run(
        self,
        *,
        rules_text: str,
        diff: str,
        invariants: list[str],
        risks: list[str],
        context: str | None = None,
    ) -> ReviewReport:
        system, user = build_reviewer_prompt(
            rules_text=rules_text,
            diff=diff,
            invariants=invariants,
            risks=risks,
            context=context,
        )

        raw = self._client.generate(
            system=system,
            user=user,
        ).strip()

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise RuntimeError("Reviewer did not return valid JSON") from e

        issues = [
            ReviewIssue(
                severity=i["severity"],
                file=i["file"],
                description=i["description"],
                reason=i["reason"],
            )
            for i in data.get("issues", [])
        ]

        return ReviewReport(
            issues=issues,
            summary=str(data.get("summary", "")),
        )
