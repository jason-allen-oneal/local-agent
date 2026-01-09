from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


# ──────────────────────────────────────────────
# Internal helpers
# ──────────────────────────────────────────────

def _git(cmd: list[str], cwd: Path) -> None:
    subprocess.run(
        ["git", *cmd],
        cwd=str(cwd),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _git_output(cmd: list[str], cwd: Path) -> str:
    return subprocess.check_output(
        ["git", *cmd],
        cwd=str(cwd),
        text=True,
    ).strip()


# ──────────────────────────────────────────────
# Repo / state utilities
# ──────────────────────────────────────────────

def get_head_sha(repo_root: Path) -> str:
    return _git_output(["rev-parse", "HEAD"], repo_root)


def assert_repo_ready(repo_root: Path) -> None:
    repo_root = repo_root.resolve()

    # Must be git repo
    try:
        _git_output(["rev-parse", "--is-inside-work-tree"], repo_root)
    except Exception:
        raise RuntimeError("Not a git repository")

    # Must be clean
    status = _git_output(["status", "--porcelain"], repo_root)
    if status:
        raise RuntimeError(
            "Working tree is not clean. Commit or stash changes before running agents."
        )

    # Must have agent directory
    agent_dir = repo_root / ".agent/worktrees"
    if not agent_dir.exists():
        raise RuntimeError(
            "Agent worktrees not found. Run `local-agent init` first."
        )

    # Validate each worktree
    for name in ["author", "impl", "verify"]:
        wt = agent_dir / name
        if not wt.exists():
            raise RuntimeError(f"Missing worktree: {wt}")

        head = _git_output(["symbolic-ref", "--short", "HEAD"], wt)
        if not head:
            raise RuntimeError(f"Detached HEAD in worktree: {wt}")


# ──────────────────────────────────────────────
# Rollback utilities
# ──────────────────────────────────────────────

def rollback_repo(repo_root: Path, sha: str) -> None:
    repo_root = repo_root.resolve()

    print(f"[rollback] resetting repo to {sha}")

    _git(["reset", "--hard", sha], repo_root)
    _git(["clean", "-fd"], repo_root)


def rollback_worktree(worktree: Path) -> None:
    worktree = worktree.resolve()

    print(f"[rollback] resetting worktree {worktree.name}")

    _git(["reset", "--hard"], worktree)
    _git(["clean", "-fd"], worktree)


# ──────────────────────────────────────────────
# Commit utilities
# ──────────────────────────────────────────────

def commit_changes(
    *,
    repo_root: Path,
    title: str,
    body: str | None = None,
) -> None:
    """
    Create a single atomic commit for all current changes.
    """

    repo_root = repo_root.resolve()

    status = _git_output(["status", "--porcelain"], repo_root)
    if not status:
        raise RuntimeError("No changes to commit")

    _git(["add", "-A"], repo_root)

    message = title
    if body:
        message += "\n\n" + body.strip()

    _git(["commit", "-m", message], repo_root)
    print("[git commit created]")


# ──────────────────────────────────────────────
# GitHub PR utilities (optional)
# ──────────────────────────────────────────────

def can_create_pr() -> bool:
    """
    Returns True if GitHub CLI is available.
    """
    return shutil.which("gh") is not None


def create_pr(
    *,
    repo_root: Path,
    title: str,
    body: str,
    base: str = "main",
) -> None:
    """
    Create a GitHub pull request using `gh`.

    This is optional and should never be treated as fatal.
    """

    if not can_create_pr():
        raise RuntimeError("GitHub CLI (gh) not available")

    repo_root = repo_root.resolve()

    subprocess.run(
        [
            "gh",
            "pr",
            "create",
            "--title",
            title,
            "--body",
            body,
            "--base",
            base,
        ],
        cwd=str(repo_root),
        check=True,
    )

    print("[GitHub PR created]")
