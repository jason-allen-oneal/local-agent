from __future__ import annotations

import subprocess
from pathlib import Path


AGENT_DIR = ".agent"
WORKTREES = {
    "author": "agent/author",
    "impl": "agent/impl",
    "verify": "agent/verify",
}


DEFAULT_AGENTS_MD = """# AGENTS.md

## Absolute Contract
- Output ONLY unified git diffs
- No explanations or markdown
- Modify only files inside this repo

## Safety
- No network calls
- No eval/exec, pickle, or unsafe subprocess usage

## Testing
- Tests must be added for behavioral changes
"""


def _run(cmd: list[str], cwd: Path) -> None:
    subprocess.run(
        cmd,
        cwd=str(cwd),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _run_out(cmd: list[str], cwd: Path) -> str:
    return subprocess.check_output(
        cmd,
        cwd=str(cwd),
        text=True,
    ).strip()


def _is_git_repo(repo_root: Path) -> bool:
    try:
        _run(["git", "rev-parse", "--is-inside-work-tree"], repo_root)
        return True
    except Exception:
        return False


def _is_repo_clean(repo_root: Path) -> bool:
    status = _run_out(["git", "status", "--porcelain"], repo_root)
    return status == ""


def _ensure_git_repo(repo_root: Path) -> None:
    repo_root = repo_root.resolve()
    if _is_git_repo(repo_root):
        return

    _run(["git", "init"], repo_root)
    print("[git init]")

    readme = repo_root / "README.md"
    if not readme.exists():
        readme.write_text("# New Project\n", encoding="utf-8")
        print("[created README.md]")

    try:
        _run(["git", "rev-parse", "HEAD"], repo_root)
    except Exception:
        _run(["git", "add", "-A"], repo_root)
        _run(["git", "commit", "-m", "chore: initial commit"], repo_root)
        print("[initial commit]")


def init_repo(repo_root: Path) -> None:
    repo_root = repo_root.resolve()

    _ensure_git_repo(repo_root)

    agent_dir = repo_root / AGENT_DIR
    worktrees_dir = agent_dir / "worktrees"
    agent_dir.mkdir(exist_ok=True)
    worktrees_dir.mkdir(exist_ok=True)

    created_or_modified = False

    agents_md = repo_root / "AGENTS.md"
    if not agents_md.exists():
        agents_md.write_text(DEFAULT_AGENTS_MD, encoding="utf-8")
        print("[created AGENTS.md]")
        created_or_modified = True

    gitignore = repo_root / ".gitignore"
    if gitignore.exists():
        text = gitignore.read_text(encoding="utf-8")
    else:
        text = ""

    if f"{AGENT_DIR}/" not in text:
        with gitignore.open("a", encoding="utf-8") as f:
            if text and not text.endswith("\n"):
                f.write("\n")
            f.write(f"{AGENT_DIR}/\n")
        print("[updated .gitignore]")
        created_or_modified = True

    for name, branch in WORKTREES.items():
        wt_path = worktrees_dir / name
        if wt_path.exists():
            continue

        branches = _run_out(["git", "branch", "--list", branch], repo_root)
        if not branches.strip():
            _run(["git", "branch", branch], repo_root)

        _run(["git", "worktree", "add", str(wt_path), branch], repo_root)
        print(f"[created worktree: {name}]")

    # ─────────────────────────────────────────────
    # AUTO-COMMIT INIT ARTIFACTS
    # ─────────────────────────────────────────────
    if created_or_modified and not _is_repo_clean(repo_root):
        _run(["git", "add", "-A"], repo_root)
        _run(
            ["git", "commit", "-m", "chore: local-agent initialization"],
            repo_root,
        )
        print("[committed local-agent initialization]")

    print("[local-agent init complete]")
