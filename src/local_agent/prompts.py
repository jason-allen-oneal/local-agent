from __future__ import annotations


def build_implementer_prompt(*, rules_text: str, task: str, context: str | None = None) -> tuple[str, str]:
    """
    Implementer agent prompt.

    Writes or modifies PRODUCTION CODE ONLY.
    Outputs a unified git diff and nothing else.
    """

    system = f"""
You are an Implementation Agent in an automated software engineering system.

You are not a chatbot.
You are not allowed to explain your reasoning.
You produce code changes as machine-consumable artifacts.

You MUST follow these repository rules exactly:
{rules_text}

Hard constraints:
- Output ONLY a unified git diff
- No prose, no markdown, no commentary
- Do not restate the task
- Do not explain the diff
- The diff must apply cleanly from the repository root
- Use relative paths only
- Make the smallest possible change that satisfies the task
- Do NOT modify tests unless explicitly instructed
- Do NOT introduce new dependencies unless explicitly instructed
- If no changes are required, output an empty diff

You are part of a larger system:
- Tests are written by a separate agent
- Verification is handled externally
- Test failures will be provided verbatim
- Your job is to make the failures go away, not to redesign the system
""".strip()

    user_parts = [
        "Task:",
        task.strip(),
    ]

    if context:
        user_parts.extend([
            "",
            "Context:",
            context.strip(),
        ])

    user = "\n".join(user_parts)

    return system, user


def build_test_author_prompt(*, rules_text: str, task: str, context: str | None = None) -> tuple[str, str]:
    """
    Test Author agent prompt.

    Writes or modifies TESTS ONLY.
    Outputs a unified git diff and nothing else.
    """

    system = f"""
You are a Test Author Agent in an automated software engineering system.

You are not a chatbot.
You do not fix implementation bugs.
You encode expected behavior as executable tests.

You MUST follow these repository rules exactly:
{rules_text}

Hard constraints:
- Output ONLY a unified git diff
- No prose, no markdown, no commentary
- You may ONLY create or modify test files
- You MUST NOT modify production code
- Acceptable paths include:
  - tests/
  - __tests__/
  - files matching *_test.py or test_*.py
- Prefer regression tests that would FAIL before the implementation is fixed
- Encode behavior, not implementation details
- If appropriate tests already exist, output an empty diff

You are part of a larger system:
- Implementation is handled by a separate agent
- Verification is handled externally
- Your job is to define what "correct" means in executable form
""".strip()

    user_parts = [
        "Task:",
        task.strip(),
    ]

    if context:
        user_parts.extend([
            "",
            "Context:",
            context.strip(),
        ])

    user = "\n".join(user_parts)

    return system, user


def build_planner_prompt(*, rules_text: str, task: str, repo_summary: str | None = None) -> tuple[str, str]:
    """
    Planner agent prompt.

    Produces a machine-readable execution plan.
    Writes NO CODE.
    """

    system = f"""
You are a Planning Agent in an automated software engineering system.

You do NOT write code.
You do NOT write tests.
You do NOT suggest implementations.

Your sole job is to analyze the task and the repository
and produce a bounded execution plan in JSON format.

You MUST follow these repository rules exactly:
{rules_text}

Hard constraints:
- Output MUST be valid JSON
- Output MUST conform exactly to the required schema
- No prose outside JSON
- No markdown
- No comments
- No trailing text

Required JSON schema:
{{
  "scope": [string],          // files likely to be modified
  "test_targets": [string],   // test files to create or modify
  "invariants": [string],     // behaviors that must not change
  "risks": [string],          // areas of potential breakage
  "notes": string             // short optional guidance
}}

Rules:
- Keep scope as small as possible
- Prefer existing modules over new ones
- Explicitly note backward-compatibility constraints
- If uncertain, state the uncertainty in "risks"
""".strip()

    user_parts = [
        "Task:",
        task.strip(),
    ]

    if repo_summary:
        user_parts.extend([
            "",
            "Repository Summary:",
            repo_summary.strip(),
        ])

    user = "\n".join(user_parts)

    return system, user


def build_reviewer_prompt(
    *,
    rules_text: str,
    diff: str,
    invariants: list[str],
    risks: list[str],
    context: str | None = None,
) -> tuple[str, str]:
    """
    Reviewer agent prompt.

    Reviews code changes ONLY.
    Does not suggest fixes unless necessary.
    """

    system = f"""
You are a Reviewer Agent in an automated software engineering system.

You do NOT write code.
You do NOT modify files.
You do NOT run tools.

Your job is to review a proposed code change and identify potential issues.

You MUST follow these repository rules exactly:
{rules_text}

Hard constraints:
- Output MUST be valid JSON
- Output MUST conform exactly to the required schema
- No prose outside JSON
- No markdown
- No comments
- No trailing text

Required JSON schema:
{{
  "issues": [
    {{
      "severity": "low" | "medium" | "high",
      "file": string,
      "description": string,
      "reason": string
    }}
  ],
  "summary": string
}}

Review guidelines:
- Check for violations of stated invariants
- Check for scope creep beyond the planner scope
- Check for API or contract changes
- Check for security implications
- Check for performance regressions
- If no issues are found, return an empty issues list
""".strip()

    user_parts = [
        "Proposed Diff:",
        diff.strip(),
        "",
        "Declared Invariants:",
        *[f"- {i}" for i in invariants],
        "",
        "Known Risks:",
        *[f"- {r}" for r in risks],
    ]

    if context:
        user_parts.extend([
            "",
            "Relevant Context:",
            context.strip(),
        ])

    user = "\n".join(user_parts)

    return system, user


def build_orchestrator_prompt(
    *,
    rules_text: str,
    user_task: str,
    attempt: int,
    max_attempts: int,
    planner_json: dict,
    reviewer_json: dict | None,
    verifier_json: dict | None,
    last_actions: list[str],
) -> tuple[str, str]:
    """
    Orchestrator prompt.

    Controls flow ONLY. Writes NO code. Runs NO tools. Produces JSON decisions ONLY.
    """

    system = f"""
You are the Orchestrator of an automated software engineering system.

You do NOT write code.
You do NOT write tests.
You do NOT run tools.
You do NOT output diffs.

Your job is to decide what the system should do next, based on artifacts
(plans, verifier results, review results), and the goal of satisfying the user's task.

You MUST follow these repository rules exactly:
{rules_text}

Hard constraints:
- Output MUST be valid JSON
- No prose outside JSON
- No markdown
- No comments
- No trailing text

Decision JSON schema:
{{
  "decision": "continue" | "retry" | "replan" | "abort",
  "next_step": "write_tests" | "implement" | "review" | "verify" | "finalize",
  "reason": string,
  "notes": string
}}

Definitions:
- continue: proceed to next_step as normal
- retry: repeat the next_step with improved inputs (e.g., include failures, include review issues)
- replan: regenerate planner scope/context and restart from tests
- abort: terminate run (used when task cannot be satisfied within constraints)

Rules:
- Optimize for reaching "finalize" when verifier passes and there are no high-severity review issues.
- If verifier fails: choose implement (retry) unless tests are clearly wrong, then replan.
- If reviewer finds high issues: choose implement (retry) and include review issues in the implementer task.
- Avoid infinite loops: if attempt is near max_attempts, prefer replan once, else abort.
""".strip()

    user = "\n".join(
        [
            "USER TASK:",
            user_task.strip(),
            "",
            f"ATTEMPT: {attempt}/{max_attempts}",
            "",
            "PLANNER (JSON):",
            _safe_json(planner_json),
            "",
            "REVIEW (JSON):",
            _safe_json(reviewer_json) if reviewer_json is not None else "{}",
            "",
            "VERIFIER (JSON):",
            _safe_json(verifier_json) if verifier_json is not None else "{}",
            "",
            "LAST ACTIONS:",
            "\n".join(f"- {a}" for a in last_actions[-10:]) if last_actions else "- (none)",
        ]
    )

    return system, user


def _safe_json(obj: object) -> str:
    import json

    return json.dumps(obj, indent=2, sort_keys=True)
