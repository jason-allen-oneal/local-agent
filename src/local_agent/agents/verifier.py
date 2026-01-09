from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from local_agent.tools import ToolResult, run_tool


@dataclass(frozen=True)
class VerifierReport:
    results: list[ToolResult]

    @property
    def ok(self) -> bool:
        return all(r.ok for r in self.results)


class VerifierAgent:
    """
    Read-only verifier.
    Runs allow-listed tools in a specific worktree.
    """

    def __init__(self, tools: Iterable[str]):
        self._tools = list(tools)

    def run(self, worktree: Path) -> VerifierReport:
        results: list[ToolResult] = []

        for tool in self._tools:
            result = run_tool(tool, worktree)
            results.append(result)

        return VerifierReport(results=results)
