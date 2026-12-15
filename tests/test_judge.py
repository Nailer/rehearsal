"""The judge survives OpenMinion dropping its typed answer (issues #720, #895)."""

import json

from openminion import AgentOutputValidationError, TurnTimeoutError

import rehearsal.agents as agents
from rehearsal.agents import JudgeReport, grade
from rehearsal.runner import _judge_from_traffic

CHECKS = ["Contains 2-5 checkpoints.", "Ends with Next action."]
VERDICTS = {"verdicts": [{"check": CHECKS[0], "passed": False, "evidence": "lists 19 checkpoints"},
                         {"check": CHECKS[1], "passed": True, "evidence": "Next action: book the kickoff"}],
            "summary": "1 of 2"}


def _ex(message: dict) -> dict:
    return {"status": 200, "request": {"messages": []}, "response": {"choices": [{"message": message}]}}


def test_reads_the_latest_valid_verdicts_from_the_judge_models_replies() -> None:
    via_respond = _ex({"tool_calls": [{"type": "function", "function": {
        "name": "respond", "arguments": json.dumps({"answer": json.dumps(VERDICTS)})}}]})
    as_text = _ex({"content": "Here you go:\n" + json.dumps(dict(VERDICTS, summary="newer"), indent=2)})
    classifier = _ex({"content": json.dumps({"intent": "task", "domain": "general"})})   # not a verdict
    assert _judge_from_traffic([via_respond]).summary == "1 of 2"
    assert _judge_from_traffic([via_respond, as_text, classifier]).summary == "newer"
    assert _judge_from_traffic([classifier]) is None


class _FakeAgent:
    """Stands in for openminion.Agent: fails the way the live run did."""
    calls = 0
    error: Exception = AgentOutputValidationError("did not validate", raw_text="rehearsal-judge: [act] ...")

    def __init__(self, **_kw) -> None:
        pass

    def __enter__(self) -> "_FakeAgent":
        return self

    def __exit__(self, *exc) -> None:
        return None

    def run(self, *_a, **_kw):
        type(self).calls += 1
        raise type(self).error


def test_grade_uses_the_judge_models_reply_before_spending_a_retry(monkeypatch) -> None:
    monkeypatch.setattr(agents, "Agent", _FakeAgent)
    _FakeAgent.calls = 0
    g = grade("cfg.json", request="r", answer="a", checks=CHECKS, timeout=5,
              recover=lambda: JudgeReport.model_validate(VERDICTS))
    assert _FakeAgent.calls == 1 and g.error is None
    assert [v.passed for v in g.verdicts] == [False, True]
    assert g.note and "did not validate" in g.note


def test_grade_retries_once_then_gives_up_when_nothing_can_be_recovered(monkeypatch) -> None:
    monkeypatch.setattr(agents, "Agent", _FakeAgent)
    _FakeAgent.calls = 0
    g = grade("cfg.json", request="r", answer="a", checks=CHECKS, timeout=5, recover=lambda: None)
    assert _FakeAgent.calls == 2 and g.verdicts == [] and "invalid JSON" in (g.error or "")


def test_a_timeout_after_the_judge_answered_is_recovered(monkeypatch) -> None:
    monkeypatch.setattr(agents, "Agent", _FakeAgent)
    monkeypatch.setattr(_FakeAgent, "error", TurnTimeoutError("Turn execution timed out after 600.00 seconds."))
    _FakeAgent.calls = 0
    g = grade("cfg.json", request="r", answer="a", checks=CHECKS, timeout=5,
              recover=lambda: JudgeReport.model_validate(VERDICTS))
    assert _FakeAgent.calls == 1 and g.note and "TurnTimeoutError" in g.note
