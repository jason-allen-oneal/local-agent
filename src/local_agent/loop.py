from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from local_agent.lib.client import OpenAIClient
from local_agent.lib.utils import load_repo_rules, get_worktree
from local_agent.lib.git import (
    get_head_sha,
    rollback_repo,
    rollback_worktree,
    commit_changes,
    can_create_pr,
    create_pr,
)
from local_agent.lib.logs import (
    ensure_run_dir,
    write_text,
    write_json,
    verifier_report_to_json,
    verifier_report_to_text,
)

from local_agent.agents.apply import apply_diff
from local_agent.agents.verifier import VerifierAgent, VerifierReport
from local_agent.agents.implementer import ImplementerAgent
from local_agent.agents.tests import TestAuthorAgent
from local_agent.agents.planner import PlannerAgent, Plan
from local_agent.agents.reviewer import ReviewerAgent, ReviewReport
from local_agent.agents.orchestrator import OrchestratorAgent, OrchestratorDecision

from local_agent.lib.context import build_context


@dataclass(frozen=True)
class LoopResult:
    ok: bool
    attempts: int
    last_verifier_report: VerifierReport | None
    review_report: ReviewReport | None


class AgentLoop:
    """
    Autonomous orchestrated loop (tab-workflow replacement):

      Planner → Context → (Write Tests / Implement / Review / Verify)* → Finalize

    - Orchestrator controls flow.
    - Commit + PR only at Finalize (user review step).
    - Rollback on abort/failure.
    """

    def __init__(
        self,
        *,
        repo_root: Path,
        client: OpenAIClient,
        verifier_tools: list[str],
        language: str = "python",
        max_attempts: int = 3,
    ):
        self.language = language

        self.repo_root = repo_root.resolve()
        self.client = client
        self.verifier = VerifierAgent(verifier_tools)
        self.verifier_tools = list(verifier_tools)
        self.max_attempts = max_attempts

        self.wt_author = get_worktree(repo_root, "author")
        self.wt_impl = get_worktree(repo_root, "impl")
        self.wt_verify = get_worktree(repo_root, "verify")

    def _rollback_all(self, sha: str) -> None:
        rollback_repo(self.repo_root, sha)
        rollback_worktree(self.wt_author)
        rollback_worktree(self.wt_impl)
        rollback_worktree(self.wt_verify)

    def run(self, task: str) -> LoopResult:
        rules = load_repo_rules(self.repo_root)
        start_sha = get_head_sha(self.repo_root)
        attempt_count = 0
        print(f"[loop] start_sha={start_sha} max_attempts={self.max_attempts}")

        run_dir = ensure_run_dir(self.repo_root)
        print(f"[loop] run_dir: {run_dir}")
        write_json(
            run_dir,
            "meta.json",
            {
                "task": task,
                "start_sha": start_sha,
                "max_attempts": self.max_attempts,
                "verifier_tools": self.verifier_tools,
            },
        )

        last_verifier_report: VerifierReport | None = None
        last_review_report: ReviewReport | None = None

        # Stored artifacts for orchestrator
        planner_blob: dict = {}
        reviewer_blob: dict | None = None
        verifier_blob: dict | None = None
        last_actions: list[str] = []

        def log_action(s: str) -> None:
            last_actions.append(s)
            write_json(run_dir, "actions.json", {"actions": last_actions})

        try:
            # ──────────────────────────────────────────────
            # 0. PLANNING
            # ──────────────────────────────────────────────
            planner = PlannerAgent(self.client)
            plan: Plan = planner.run(rules_text=rules.text, task=task)

            planner_blob = {
                "scope": plan.scope,
                "test_targets": plan.test_targets,
                "invariants": plan.invariants,
                "risks": plan.risks,
                "notes": plan.notes,
            }
            write_json(run_dir, "planner.json", planner_blob)

            print("[planner]")
            print(f"  scope: {plan.scope}")
            print(f"  test_targets: {plan.test_targets}")
            print(f"  invariants: {plan.invariants}")
            print(f"  risks: {plan.risks}")
            if plan.notes:
                print(f"  notes: {plan.notes}")

            # ──────────────────────────────────────────────
            # 1. CONTEXT BUILD
            # ──────────────────────────────────────────────
            context = build_context(repo_root=self.repo_root, scope=plan.scope)
            print(f"[loop] context length: {len(context)}")
            write_text(run_dir, "context.txt", context)
            log_action("context:built")

            orch = OrchestratorAgent(self.client)

            # State flags
            have_tests_diff = False
            have_impl_diff = False
            last_impl_diff = ""
            last_test_diff = ""

            for attempt in range(1, self.max_attempts + 1):
                attempt_count = attempt
                print(f"\n=== ORCH ATTEMPT {attempt}/{self.max_attempts} ===")

                # Decide next step based on current artifacts
                decision: OrchestratorDecision = orch.decide(
                    rules_text=rules.text,
                    user_task=task,
                    attempt=attempt,
                    max_attempts=self.max_attempts,
                    planner_json=planner_blob,
                    reviewer_json=reviewer_blob,
                    verifier_json=verifier_blob,
                    last_actions=last_actions,
                )
                write_json(
                    run_dir,
                    f"orchestrator_{attempt:02d}.json",
                    {
                        "decision": decision.decision,
                        "next_step": decision.next_step,
                        "reason": decision.reason,
                        "notes": decision.notes,
                    },
                )
                print(
                    f"[orchestrator] decision={decision.decision} next={decision.next_step} reason={decision.reason}"
                )
                log_action(f"orch:{decision.decision}:{decision.next_step}")

                if decision.decision == "abort":
                    raise RuntimeError(f"orchestrator abort: {decision.reason}")

                if decision.decision == "replan":
                    # Regenerate plan/context, reset downstream artifacts
                    plan = planner.run(rules_text=rules.text, task=task)
                    planner_blob = {
                        "scope": plan.scope,
                        "test_targets": plan.test_targets,
                        "invariants": plan.invariants,
                        "risks": plan.risks,
                        "notes": plan.notes,
                    }
                    write_json(run_dir, "planner.json", planner_blob)

                    context = build_context(repo_root=self.repo_root, scope=plan.scope)
                    write_text(run_dir, "context.txt", context)

                    reviewer_blob = None
                    verifier_blob = None
                    last_verifier_report = None
                    last_review_report = None
                    have_tests_diff = False
                    have_impl_diff = False
                    last_impl_diff = ""
                    last_test_diff = ""
                    log_action("replan:done")
                    continue

                # ──────────────────────────────────────────
                # Execute next_step
                # ──────────────────────────────────────────
                if decision.next_step == "write_tests":
                    author = TestAuthorAgent(self.client)
                    author_result = author.run(
                        rules_text=rules.text,
                        task=task,
                        context=context,
                    )
                    print("[loop] tests generated by TestAuthorAgent")
                    last_test_diff = author_result.diff
                    write_text(run_dir, "test_diff.patch", last_test_diff)
                    have_tests_diff = bool(last_test_diff.strip())
                    print(f"[loop] tests diff size: {len(last_test_diff)} chars; has diff: {have_tests_diff}")
                    if have_tests_diff:
                        preview = "\n".join(last_test_diff.splitlines()[:20])
                        print(f"[loop] tests diff preview:\n{preview}")
                    log_action("tests:generated")

                    if have_tests_diff:
                        res = apply_diff(self.repo_root, last_test_diff)
                        print(f"[loop] apply tests ok={res.ok}")
                        if res.stdout:
                            print(f"[loop] apply tests stdout:\n{res.stdout}")
                        if res.stderr:
                            print(f"[loop] apply tests stderr:\n{res.stderr}")
                        write_json(
                            run_dir,
                            "apply_tests.json",
                            {"ok": res.ok, "stdout": res.stdout, "stderr": res.stderr},
                        )
                        log_action(f"tests:applied:{res.ok}")
                        if not res.ok:
                            raise RuntimeError("test apply failed")

                    # After tests, verifier artifact becomes stale
                    verifier_blob = None
                    continue

                if decision.next_step == "implement":
                    # Build an augmented implementer task from verifier + reviewer
                    augmented = task

                    if verifier_blob and verifier_blob.get("results"):
                        augmented += "\n\nVerifier failures:\n"
                        for r in verifier_blob.get("results", []):
                            if not r.get("ok", True):
                                augmented += f"\n[{r.get('name','')}]"
                                augmented += f"\n{(r.get('stdout') or '')}{(r.get('stderr') or '')}"

                    if reviewer_blob and reviewer_blob.get("issues"):
                        augmented += "\n\nReviewer issues:\n"
                        for i in reviewer_blob.get("issues", []):
                            augmented += (
                                f"\n[{i.get('severity','')} {i.get('file','')}] "
                                f"{i.get('description','')}\nReason: {i.get('reason','')}"
                            )
                    print(f"[loop] augmented task length={len(augmented)}")

                    impl = ImplementerAgent(self.client)
                    print("[loop] invoking ImplementerAgent")
                    impl_result = impl.run(
                        rules_text=rules.text,
                        task=augmented,
                        context=context,
                    )

                    last_impl_diff = impl_result.diff
                    write_text(run_dir, "impl_diff.patch", last_impl_diff)
                    have_impl_diff = bool(last_impl_diff.strip())
                    print(f"[loop] impl diff size: {len(last_impl_diff)} chars; has diff: {have_impl_diff}")
                    if have_impl_diff:
                        preview = "\n".join(last_impl_diff.splitlines()[:20])
                        print(f"[loop] impl diff preview:\n{preview}")
                    log_action("impl:generated")

                    if not have_impl_diff:
                        raise RuntimeError("no code changes produced")

                    res = apply_diff(self.repo_root, last_impl_diff)
                    print(f"[loop] apply impl ok={res.ok}")
                    if res.stdout:
                        print(f"[loop] apply impl stdout:\n{res.stdout}")
                    if res.stderr:
                        print(f"[loop] apply impl stderr:\n{res.stderr}")
                    write_json(
                        run_dir,
                        "apply_impl.json",
                        {"ok": res.ok, "stdout": res.stdout, "stderr": res.stderr},
                    )
                    log_action(f"impl:applied:{res.ok}")
                    if not res.ok:
                        raise RuntimeError("code apply failed")

                    # After code change, verifier/reviewer artifacts become stale
                    reviewer_blob = None
                    verifier_blob = None
                    continue

                if decision.next_step == "review":
                    # Reviewer reviews latest impl diff. If none, review is meaningless.
                    if not last_impl_diff.strip():
                        reviewer_blob = {"issues": [], "summary": "No implementation diff to review."}
                        write_json(run_dir, "review.json", reviewer_blob)
                        log_action("review:skipped_no_diff")
                        continue

                    reviewer = ReviewerAgent(self.client)
                    last_review_report = reviewer.run(
                        rules_text=rules.text,
                        diff=last_impl_diff,
                        invariants=planner_blob.get("invariants", []),
                        risks=planner_blob.get("risks", []),
                        context=context,
                    )
                    print(f"[loop] reviewer issues: {len(last_review_report.issues)}")

                    reviewer_blob = {
                        "summary": last_review_report.summary,
                        "issues": [
                            {
                                "severity": i.severity,
                                "file": i.file,
                                "description": i.description,
                                "reason": i.reason,
                            }
                            for i in last_review_report.issues
                        ],
                    }
                    write_json(run_dir, "review.json", reviewer_blob)

                    if reviewer_blob["issues"]:
                        print("[reviewer flagged issues]")
                        for issue in reviewer_blob["issues"]:
                            print(f"  [{issue['severity']}] {issue['file']}: {issue['description']}")

                    log_action("review:done")
                    continue

                if decision.next_step == "verify":
                    print(f"[loop] running verifier in wt={self.wt_verify}")
                    last_verifier_report = self.verifier.run(self.wt_verify)
                    verifier_blob = verifier_report_to_json(last_verifier_report)
                    write_json(run_dir, "verifier.json", verifier_blob)
                    write_text(run_dir, "verifier.txt", verifier_report_to_text(last_verifier_report))
                    log_action(f"verify:ok={verifier_blob.get('ok')}")

                    if last_verifier_report.ok:
                        print("[verification OK]")
                    else:
                        print("[verification FAILED]")
                        print(f"[loop] verifier report written to {run_dir / 'verifier.txt'}")

                    continue

                if decision.next_step == "finalize":
                    # Require verifier ok before finalizing.
                    if not verifier_blob or not verifier_blob.get("ok", False):
                        print("[loop] finalize blocked: verifier not ok or missing")
                        log_action("finalize:blocked_verifier_not_ok")
                        verifier_blob = verifier_blob  # no-op
                        continue

                    # Block finalize if reviewer has HIGH issues.
                    if reviewer_blob:
                        highs = [i for i in reviewer_blob.get("issues", []) if i.get("severity") == "high"]
                        if highs:
                            print("[loop] finalize blocked: high review issues")
                            log_action("finalize:blocked_high_review_issues")
                            continue

                    # Commit + optional PR is the user review step.
                    commit_title = f"agent: {task}"
                    body_lines: list[str] = []
                    print(f"[loop] committing with title: {commit_title}")

                    inv = planner_blob.get("invariants", []) or []
                    risks = planner_blob.get("risks", []) or []

                    if inv:
                        body_lines.append("Invariants:")
                        body_lines.extend(f"- {i}" for i in inv)

                    if risks:
                        body_lines.append("")
                        body_lines.append("Risks considered:")
                        body_lines.extend(f"- {r}" for r in risks)

                    if reviewer_blob:
                        body_lines.append("")
                        body_lines.append("Reviewer summary:")
                        body_lines.append(reviewer_blob.get("summary", ""))

                    commit_body = "\n".join(body_lines).strip()

                    commit_changes(
                        repo_root=self.repo_root,
                        title=commit_title,
                        body=commit_body if commit_body else None,
                    )
                    write_json(run_dir, "result.json", {"ok": True, "attempts": attempt})
                    log_action("finalize:committed")

                    if can_create_pr():
                        try:
                            create_pr(
                                repo_root=self.repo_root,
                                title=commit_title,
                                body=commit_body if commit_body else commit_title,
                            )
                            write_json(run_dir, "pr.json", {"created": True})
                            log_action("finalize:pr_created")
                        except Exception as e:
                            print(f"[PR creation skipped] {e}")
                            write_json(run_dir, "pr.json", {"created": False, "error": str(e)})
                            log_action("finalize:pr_failed")

                    print(f"[logs] {run_dir}")

                    return LoopResult(
                        ok=True,
                        attempts=attempt,
                        last_verifier_report=last_verifier_report,
                        review_report=last_review_report,
                    )

                raise RuntimeError(f"Unknown orchestrator next_step: {decision.next_step}")

            raise RuntimeError("max attempts exceeded")

        except Exception as e:
            print(f"[loop FAILED] {e}")
            print(f"[loop] actions before failure: {last_actions}")
            self._rollback_all(start_sha)
            write_json(
                run_dir,
                "result.json",
                {"ok": False, "error": str(e), "attempts": attempt_count},
            )
            print(f"[logs] {run_dir}")

            return LoopResult(
                ok=False,
                attempts=attempt_count,
                last_verifier_report=last_verifier_report,
                review_report=last_review_report,
            )
