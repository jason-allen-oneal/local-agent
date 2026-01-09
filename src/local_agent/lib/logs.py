from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_run_id() -> str:
    # Example: 20260107T213045Z
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def ensure_run_dir(repo_root: Path, run_id: str | None = None) -> Path:
    repo_root = repo_root.resolve()
    rid = run_id or _utc_run_id()
    run_dir = repo_root / ".agent" / "logs" / rid
    run_dir.mkdir(parents=True, exist_ok=False)
    return run_dir


def write_text(run_dir: Path, name: str, content: str) -> None:
    p = run_dir / name
    p.write_text(content, encoding="utf-8")


def write_json(run_dir: Path, name: str, data: Any) -> None:
    p = run_dir / name

    def default(o: Any) -> Any:
        if is_dataclass(o) and not isinstance(o, type):
            return asdict(o)
        if isinstance(o, Path):
            return str(o)
        return str(o)

    p.write_text(
        json.dumps(data, indent=2, sort_keys=True, default=default) + "\n",
        encoding="utf-8",
    )


def append_text(run_dir: Path, name: str, content: str) -> None:
    p = run_dir / name
    with p.open("a", encoding="utf-8") as f:
        f.write(content)


def verifier_report_to_json(report: Any) -> dict[str, Any]:
    """
    Best-effort serialization for VerifierReport-like objects:
    expects .ok and .results where each result has name/ok/stdout/stderr.
    """
    results = []
    for r in getattr(report, "results", []) or []:
        results.append(
            {
                "name": getattr(r, "name", ""),
                "ok": bool(getattr(r, "ok", False)),
                "stdout": getattr(r, "stdout", "") or "",
                "stderr": getattr(r, "stderr", "") or "",
            }
        )
    return {"ok": bool(getattr(report, "ok", False)), "results": results}


def verifier_report_to_text(report: Any) -> str:
    """
    Human-readable verifier output for quick scanning.
    """
    lines: list[str] = []
    lines.append(f"ok={bool(getattr(report, 'ok', False))}")
    for r in getattr(report, "results", []) or []:
        lines.append("")
        lines.append(f"[{getattr(r, 'name', '')}] ok={bool(getattr(r, 'ok', False))}")
        out = (getattr(r, "stdout", "") or "").rstrip()
        err = (getattr(r, "stderr", "") or "").rstrip()
        if out:
            lines.append("--- stdout ---")
            lines.append(out)
        if err:
            lines.append("--- stderr ---")
            lines.append(err)
    lines.append("")
    return "\n".join(lines)
