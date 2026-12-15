"""The three OpenMinion agents Rehearsal uses, all through the public SDK.

- actor:  the agent under test. A plain `Agent` with no extra instructions, so the skill is its only guide.
- judge:  an `Agent[str, JudgeReport]` that marks one answer against the skill's checks (typed output).
- writer: an `Agent[str, DraftCases]` that drafts practice requests from a skill (typed output).

Judge and writer run under profiles that see no skills, so the skill under test cannot leak into
grading. Instructions stay short on purpose: OpenMinion silently truncates long `instructions`
(openminion#811), so the details travel in the message instead.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from openminion import Agent, AgentOutputValidationError, ProviderError, TurnTimeoutError
from pydantic import BaseModel, Field

from .workspace import ACTOR, JUDGE, WRITER

FILE_TOOLS = ("file.",)  # OpenMinion confines file tools to tool_workspace_root (the rehearsal sandbox)


# ---------------------------------------------------------------------------------------------
# actor
# ---------------------------------------------------------------------------------------------
@dataclass
class Approval:
    tool: str
    allowed: bool
    preview: str


@dataclass
class ActorResult:
    text: str = ""
    run_state: str | None = None
    session_id: str = ""
    stats: dict[str, Any] = field(default_factory=dict)
    purposes: dict[str, int] = field(default_factory=dict)
    approvals: list[Approval] = field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0


def strip_speaker(text: str, name: str) -> str:
    """OpenMinion prefixes the reply with the agent's name (openminion#1022); grade the reply itself."""
    prefix = f"{name}: "
    return text[len(prefix):] if text.startswith(prefix) else text


def _as_dict(value: Any) -> dict[str, Any]:
    """Run metadata values arrive as JSON strings (e.g. llm_call_counts_by_purpose)."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            loaded = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return {}


def run_actor(config_path: str, request: str, *, session_id: str, timeout: float) -> ActorResult:
    out = ActorResult(session_id=session_id)

    def approve(tool_name: str, args: dict[str, Any], preview: str) -> bool:
        allowed = any(str(tool_name).startswith(p) for p in FILE_TOOLS)
        out.approvals.append(Approval(tool=str(tool_name), allowed=allowed, preview=str(preview)[:300]))
        return allowed

    started = time.monotonic()
    try:
        with Agent(config_path=config_path, agent_id=ACTOR, session_id=session_id) as agent:
            result = agent.run(request, timeout_seconds=timeout, approval_callback=approve)
        out.text = strip_speaker(result.text, ACTOR)
        out.run_state = result.run_state
        out.stats = dict(result.stats)
        out.purposes = {k: v for k, v in _as_dict(result.metadata.get("llm_call_counts_by_purpose")).items() if v}
    except ProviderError as exc:
        out.error = f"provider error {getattr(exc, 'code', '')}: {getattr(exc, 'message', exc)}"
    except TurnTimeoutError as exc:
        out.error = f"turn timeout: {exc}"
    except Exception as exc:  # report, never crash the whole rehearsal
        out.error = f"{type(exc).__name__}: {exc}"
    out.seconds = time.monotonic() - started
    return out


# ---------------------------------------------------------------------------------------------
# judge
# ---------------------------------------------------------------------------------------------
class CheckVerdict(BaseModel):
    check: str = Field(description="the check, copied exactly")
    passed: bool
    evidence: str = Field(description="a short quote from the answer that proves it, or why it fails")


class JudgeReport(BaseModel):
    verdicts: list[CheckVerdict]
    summary: str = ""


JUDGE_INSTRUCTIONS = (
    "You grade one answer against a numbered list of checks. Judge only what the answer text shows. "
    "A check passes only if the answer clearly satisfies it. Return JSON only, matching the schema."
)


@dataclass
class Grading:
    verdicts: list[CheckVerdict] = field(default_factory=list)
    summary: str = ""
    error: str | None = None
    note: str | None = None   # set when the verdicts were read from the judge model's reply, not from OpenMinion

    @property
    def passed(self) -> int:
        return sum(1 for v in self.verdicts if v.passed)


RECOVERED = "OpenMinion did not return the judge's verdicts ({why}); read from the judge model's own reply"


def grade(config_path: str, *, request: str, answer: str, checks: list[str], timeout: float,
          recover: Callable[[], JudgeReport | None] | None = None) -> Grading:
    """Grade one answer with a typed judge agent. OpenMinion sometimes replaces a valid typed answer with a
    canned reply (issues #720, #895) or times out after the model has answered; `recover` then reads the
    verdicts the judge model actually sent (from the recorded calls) before any retry is spent."""
    numbered = "\n".join(f"{i}. {c}" for i, c in enumerate(checks, 1))
    message = (
        f"CHECKS (grade every one, in order, copying each check text exactly):\n{numbered}\n\n"
        f"USER REQUEST:\n{request}\n\n"
        f"ANSWER TO GRADE:\n<<<\n{answer}\n>>>\n\n"
        'Reply with JSON: {"verdicts": [{"check": "...", "passed": true, "evidence": "..."}], "summary": "..."}'
    )
    last_error = None
    for _ in range(2):
        try:
            with Agent(
                config_path=config_path,
                agent_id=JUDGE,
                session_id=f"rehearsal-judge-{uuid.uuid4().hex[:10]}",
                instructions=JUDGE_INSTRUCTIONS,
                output_type=JudgeReport,
            ) as judge:
                report: JudgeReport = judge.run(message, timeout_seconds=timeout).output
            return Grading(verdicts=_align(report.verdicts, checks), summary=report.summary)
        except AgentOutputValidationError as exc:
            last_error, why, final = f"judge returned invalid JSON: {str(exc)[:200]}", "its reply did not validate", False
        except (ProviderError, TurnTimeoutError) as exc:
            last_error, why, final = f"judge failed: {exc}", type(exc).__name__, True
        except Exception as exc:
            last_error, why, final = f"judge failed: {type(exc).__name__}: {exc}", type(exc).__name__, True
        found = recover() if recover else None
        if found is not None and found.verdicts:
            return Grading(verdicts=_align(found.verdicts, checks), summary=found.summary, note=RECOVERED.format(why=why))
        if final:
            break
    return Grading(error=last_error)


def _align(verdicts: list[CheckVerdict], checks: list[str]) -> list[CheckVerdict]:
    """Keep one verdict per check, in check order; a check the judge skipped counts as not passed."""
    by_text = {v.check.strip().lower(): v for v in verdicts}
    aligned: list[CheckVerdict] = []
    for i, check in enumerate(checks):
        v = by_text.get(check.strip().lower()) or (verdicts[i] if i < len(verdicts) else None)
        aligned.append(CheckVerdict(check=check, passed=bool(v and v.passed), evidence=(v.evidence if v else "not graded")))
    return aligned


# ---------------------------------------------------------------------------------------------
# writer
# ---------------------------------------------------------------------------------------------
class DraftCase(BaseModel):
    id: str = Field(description="short-kebab-case id")
    request: str = Field(description="what a real user would type")
    expect: Literal["use", "skip"]
    note: str = ""


class DraftCases(BaseModel):
    cases: list[DraftCase]


WRITER_INSTRUCTIONS = (
    "You write practice requests that test whether an AI agent uses one skill at the right moments. "
    "Return JSON only, matching the schema."
)


def draft_cases(config_path: str, *, title: str, description: str, triggers: list[str], n_use: int, n_skip: int,
                timeout: float) -> list[DraftCase]:
    trig = "\n".join(f"- {t}" for t in triggers) or "- (none declared)"
    message = (
        f"SKILL: {title}\nWHAT IT DOES: {description}\nWHEN TO USE IT:\n{trig}\n\n"
        f"Write {n_use} requests where the agent SHOULD use this skill (expect: use), phrased the way different "
        f"people really ask, not copying the trigger words. Then write {n_skip} near-miss requests on a nearby "
        f"topic where the skill should NOT be used (expect: skip).\n"
        'Reply with JSON: {"cases": [{"id": "...", "request": "...", "expect": "use", "note": "..."}]}'
    )
    with Agent(
        config_path=config_path,
        agent_id=WRITER,
        session_id=f"rehearsal-writer-{uuid.uuid4().hex[:10]}",
        instructions=WRITER_INSTRUCTIONS,
        output_type=DraftCases,
    ) as writer:
        return writer.run(message, timeout_seconds=timeout).output.cases
