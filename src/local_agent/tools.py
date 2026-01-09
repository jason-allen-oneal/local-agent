from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ToolResult:
    name: str
    ok: bool
    returncode: int
    stdout: str
    stderr: str


# Explicit allowlist. Expand deliberately.
ALLOWED_TOOLS: dict[str, list[str]] = {
    "pytest": ["pytest"],
    "ruff": ["ruff", "check", "."],
    "mypy": ["mypy", "."],
}


def run_tool(name: str, repo_root: Path) -> ToolResult:
    if name not in ALLOWED_TOOLS:
        raise PermissionError(f"Tool '{name}' is not allowed")

    cmd = ALLOWED_TOOLS[name]

    proc = subprocess.run(
        cmd,
        cwd=str(repo_root),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    return ToolResult(
        name=name,
        ok=(proc.returncode == 0),
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
    )
