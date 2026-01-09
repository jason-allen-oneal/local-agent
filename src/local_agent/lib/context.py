from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Iterable


MAX_FILE_BYTES = 50_000  # hard cap per file


def _read_file(path: Path) -> str:
    data = path.read_text(encoding="utf-8", errors="replace")
    if len(data.encode("utf-8")) > MAX_FILE_BYTES:
        return data[:MAX_FILE_BYTES] + "\n\n[TRUNCATED]"
    return data


def _grep_refs(repo_root: Path, terms: Iterable[str]) -> list[str]:
    refs: list[str] = []

    for term in terms:
        try:
            out = subprocess.check_output(
                ["git", "grep", "-n", term],
                cwd=str(repo_root),
                text=True,
            )
            refs.extend(out.strip().splitlines())
        except subprocess.CalledProcessError:
            continue

    return refs


def build_context(
    *,
    repo_root: Path,
    scope: Iterable[str],
    extra_terms: Iterable[str] | None = None,
) -> str:
    """
    Build a focused context bundle for agents.

    - Includes contents of scoped files
    - Greps references for key symbols
    """

    repo_root = repo_root.resolve()
    sections: list[str] = []

    scope_paths: list[Path] = []
    for rel in scope:
        p = repo_root / rel
        if p.exists() and p.is_file():
            scope_paths.append(p)

    sections.append("RELEVANT FILES:")
    for p in scope_paths:
        sections.append(f"- {p.relative_to(repo_root)}")

    for p in scope_paths:
        sections.append("")
        sections.append(f"FILE: {p.relative_to(repo_root)}")
        sections.append("---")
        sections.append(_read_file(p))

    # Optional reference scan
    if extra_terms:
        refs = _grep_refs(repo_root, extra_terms)
        if refs:
            sections.append("")
            sections.append("REFERENCES:")
            sections.extend(refs)

    return "\n".join(sections)
