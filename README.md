# Local-Agent

Core logic and logic-scaffold for local-first AI agents.

## Overview
Local-Agent provides a structured environment for AI agents to operate within a workspace, enforcing strict behavioral contracts and safety constraints.

## Behavior Gating
Agent behavior is governed by the `AGENTS.md` contract. Any agent operating in this repository is bound by the rules defined therein, which include:
- Absolute autonomy within task boundaries.
- Strict workspace isolation (no absolute paths or path traversal).
- Prohibited unsafe operations (no network access, no secrets handling, no unsafe code execution).

## Structure
- `src/`: Core logic and agent implementations.
- `AGENTS.md`: Authoritative behavior contract.
- `pyproject.toml`: Environment and dependency configuration.
