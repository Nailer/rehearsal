from rehearsal.agents import CheckVerdict
from rehearsal.observe import said_in_other_words
from rehearsal.casefile import Case, Plan
from rehearsal.runner import CaseResult, _score, _unseen_failures, _verdict, same_answer

CANNED = "I could not safely update the task conditions. Please restate the current task and its required conditions."
CHECKS = ["Contains 2-5 checkpoints.", "Every task has Action and Verify.", "Ends with Next action."]


def _case(**changes) -> CaseResult:
    base = dict(id="c", request="r", expect="use", picked=True, picked_ids=["plan-checkpoints"], selector_ran=True,
                trigger_ok=True, delivery_ratio=0.12, snippet_truncated=True, delivered=[], partial=[], missing=[],
                answer="Stage 1", run_state="completed", actor_error=None, calls=2, prompt_tokens=8000,
                completion_tokens=100, tokens_estimated=False, seconds=1.0, snippet_tokens=146)
    base.update(changes)
    return CaseResult(**base)


def test_same_answer_spots_a_canned_reply() -> None:
    plan = "Here is a staged rollout plan. Stage 1: design the billing page and agree on success metrics."
    assert same_answer(plan, plan)
    assert same_answer(plan, "  " + plan.replace(" ", "\n", 3))   # whitespace does not matter
    assert same_answer("Nairobi", "Nairobi")
    assert not same_answer(plan, CANNED)
    assert same_answer(plan, "")                                    # nothing shown: an error, not a swap


def test_failed_checks_that_never_reached_the_model() -> None:
    verdicts = [CheckVerdict(check=CHECKS[0], passed=False, evidence=""),
                CheckVerdict(check=CHECKS[1], passed=False, evidence=""),
                CheckVerdict(check=CHECKS[2], passed=True, evidence=""),
                CheckVerdict(check="A check the plan added.", passed=False, evidence="")]
    reached = ["step: Step 1 - Restate the goal: One sentence.", "check: Every task has Action and Verify."]
    assert _unseen_failures(verdicts, CHECKS, reached) == [CHECKS[0]]


def test_a_rule_said_in_other_words_counts_as_reached() -> None:
    # The block plan-checkpoints really delivers: its Skill Card repeats two of the three checks.
    card = ("Summary: - **Goal:** Produce a checkpointed plan with verifiable tasks. - **Hard rules:** Tasks are "
            "2-10 minutes; each task has Action + Verify; end with Next action. Procedure: ## Step 1 - Restate the goal")
    assert said_in_other_words("Ends with Next action.", card)
    assert said_in_other_words("Every task has Action and Verify.", card)
    assert not said_in_other_words("Contains 2-5 checkpoints.", card)


def test_runtime_problems_are_warnings_not_the_skills_fault() -> None:
    plan = Plan(skill="SKILL.md", cases=[Case(id="a", request="r", expect="use")])
    cases = [
        _case(id="a", answer=CANNED, answer_replaced=True, model_answer="Stage 1: design.",
              replaced_because="the model's task_update (start) had no objective",
              checks=[CheckVerdict(check=CHECKS[2], passed=False, evidence="")], checks_unseen=[CHECKS[2]]),
        _case(id="b", checks=[CheckVerdict(check=CHECKS[2], passed=True, evidence="")]),
    ]
    score = _score(cases, judge_tokens=0)
    assert (score.answers_replaced, score.checks_failed_unseen, score.snippet_tokens) == (1, 1, 146)
    verdict, reasons, warnings = _verdict(score, plan, [CHECKS[2]], cases)
    assert verdict == "FAIL"
    assert reasons == ["answers passed 50% of the skill's checks (needs 75%); 1 of the 1 failed checks never reached the model"]
    assert warnings[0].startswith("OpenMinion replaced 1 of 2 answers with a canned reply")
    assert "had no objective" in warnings[0] and "#719" in warnings[0]
    assert "~146 tokens" in warnings[1]
