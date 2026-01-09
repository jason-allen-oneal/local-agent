from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class ApplyResult:
    ok: bool
    returncode: int
    stdout: str
    stderr: str


def _repo_root(repo_root: Path) -> Path:
    return repo_root.resolve()


def _assert_within_repo(repo_root: Path, p: Path) -> None:
    repo_root = _repo_root(repo_root)
    p = p.resolve()
    try:
        p.relative_to(repo_root)
    except ValueError as e:
        raise PermissionError(f"Refusing to touch path outside repo: {p}") from e


def _iter_diff_paths(unified_diff: str) -> Iterable[str]:
    """
    Extract paths from 'diff --git a/... b/...' lines.
    This is a simple allowlist gate before we hand diff to git apply.
    """
    for line in unified_diff.splitlines():
        line = line.rstrip("\n")
        if line.startswith("diff --git "):
            # format: diff --git a/path b/path
            parts = line.split()
            if len(parts) >= 4:
                a = parts[2]
                b = parts[3]
                if a.startswith("a/"):
                    yield a[2:]
                if b.startswith("b/"):
                    yield b[2:]


def validate_diff_paths(repo_root: Path, unified_diff: str) -> None:
    """
    Prevent absolute paths or traversal by validating each referenced file path
    resolves under repo_root.
    """
    repo_root = _repo_root(repo_root)

    for rel in _iter_diff_paths(unified_diff):
        rel = rel.strip()

        # reject absolute paths
        while rel.startswith("/"):
            raise PermissionError(f"Refusing absolute path in diff: {rel}")

        # Normalize and validate resolution stays inside repo
        _assert_within_repo(repo_root, repo_root / rel)


def apply_diff(repo_root: Path, unified_diff: str) -> ApplyResult:
    """
    Apply diff using 'git apply' in the target repo.
    """
    repo_root = _repo_root(repo_root)
    print(f"[apply_diff] target={repo_root} diff_len={len(unified_diff)}")
    validate_diff_paths(repo_root, unified_diff)

    proc = subprocess.run(
        ["git", "apply", "--whitespace=nowarn"],
        input=unified_diff.encode("utf-8"),
        cwd=str(repo_root),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        print(f"[apply_diff] returncode={proc.returncode}")
        if proc.stdout:
            print(f"[apply_diff] stdout:\n{proc.stdout.decode('utf-8', errors='replace')}")
        if proc.stderr:
            print(f"[apply_diff] stderr:\n{proc.stderr.decode('utf-8', errors='replace')}")

    return ApplyResult(
        ok=(proc.returncode == 0),
        returncode=proc.returncode,
        stdout=proc.stdout.decode("utf-8", errors="replace"),
        stderr=proc.stderr.decode("utf-8", errors="replace"),
    )
