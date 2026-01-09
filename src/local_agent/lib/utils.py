from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

WORKTREE_ROOT = Path(".agent/worktrees")

ROLE_WORKTREES = {
    "author": "author",
    "impl": "impl",
    "verify": "verify",
}

VERIFIER_PROFILES = {
    "python": ["pytest", "ruff", "mypy"],
    "node": [
        ["npm", "test"],
        ["npm", "run", "lint"],
        ["npm", "run", "typecheck"],
    ],
}

@dataclass(frozen=True)
class RepoRules:
    path: Path
    text: str


def load_repo_rules(repo_root: Path, filename: str = "AGENTS.md") -> RepoRules:
    """
    Load AGENTS.md from the given repository root.

    This is intentionally strict:
    - Missing file is an error
    - Empty file is an error
    """
    repo_root = repo_root.resolve()
    rules_path = (repo_root / filename).resolve()

    if not rules_path.exists():
        raise FileNotFoundError(f"Missing {filename} in repo root: {repo_root}")

    text = rules_path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{filename} is empty: {rules_path}")

    return RepoRules(path=rules_path, text=text)


def get_worktree(repo_root: Path, role: str) -> Path:
    if role not in ROLE_WORKTREES:
        raise ValueError(f"Unknown role: {role}")

    wt = repo_root / WORKTREE_ROOT / ROLE_WORKTREES[role]
    if not wt.exists():
        raise RuntimeError(
            f"Worktree for role '{role}' not found at {wt}. "
            f"Run `local-agent init` first."
        )

    return wt.resolve()
