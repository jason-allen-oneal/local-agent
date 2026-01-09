from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from local_agent import __version__
from local_agent.lib.client import OpenAIClient, load_openai_config
from local_agent.lib.utils import VERIFIER_PROFILES, load_repo_rules
from local_agent.loop import AgentLoop
from local_agent.init import init_repo
from local_agent.lib.git import assert_repo_ready

def cmd_init() -> int:
    repo_root = Path.cwd().resolve()
    init_repo(repo_root)
    return 0

def _repo_root_from_cwd() -> Path:
    return Path.cwd().resolve()


def cmd_doctor() -> int:
    load_dotenv()

    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    model = (os.environ.get("OPENAI_MODEL") or "").strip()

    print(f"local-agent {__version__}")
    print(f"OPENAI_API_KEY set: {'yes' if key else 'no'}")
    print(f"OPENAI_MODEL: {model if model else '(not set)'}")

    if not key:
        print("ERROR: OPENAI_API_KEY is missing.")
        return 2

    return 0


def cmd_loop(task: str, max_attempts: int, language: str) -> int:
    repo_root = Path.cwd().resolve()
    load_dotenv(repo_root / ".env", override=False)

    repo_root = Path.cwd().resolve()
    print(f"[cli] repo_root={repo_root} language={language} max_attempts={max_attempts}")

    assert_repo_ready(repo_root)
    load_repo_rules(repo_root)

    cfg = load_openai_config()
    client = OpenAIClient(cfg)

    verifier_tools = VERIFIER_PROFILES[language]
    

    loop = AgentLoop(
        repo_root=repo_root,
        client=client,
        verifier_tools=verifier_tools,
        max_attempts=max_attempts,
        language=language,
    )

    result = loop.run(task)

    if result.ok:
        print(f"\n[loop SUCCESS after {result.attempts} attempt(s)]")
        return 0

    print(f"\n[loop FAILED after {result.attempts} attempt(s)]")
    return 2



def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="local-agent")
    p.add_argument("--version", action="store_true")

    sub = p.add_subparsers(dest="command", required=False)

    sub.add_parser("doctor")

    lp = sub.add_parser("loop", help="Run regression-first agent loop")
    lp.add_argument("--task", required=True)
    lp.add_argument("--max-attempts", type=int, default=3)
    lp.add_argument(
        "--language",
        choices=["python", "node"],
        default="python",
        help="Project language (affects verification and conventions)",
    )


    sub.add_parser("init", help="Prepare repo for local-agent usage")

    return p


def main(argv: list[str] | None = None) -> None:
    if argv is None:
        argv = sys.argv[1:]

    args = build_parser().parse_args(argv)

    if args.version:
        print(__version__)
        raise SystemExit(0)

    if args.command == "doctor":
        raise SystemExit(cmd_doctor())

    if args.command == "loop":
        raise SystemExit(cmd_loop(args.task, args.max_attempts, args.language))
    
    if args.command == "init":
        raise SystemExit(cmd_init())


    raise SystemExit(0)
