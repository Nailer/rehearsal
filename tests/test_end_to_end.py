"""Drives the real OpenMinion 0.1.26 runtime through the SDK against a local scripted model."""

import json
from pathlib import Path

import pytest

from rehearsal.recorder import Recorder
from rehearsal.runner import check_skills, rehearse
from rehearsal.stub import StubModel, pick_by_keywords

pytestmark = pytest.mark.slow


def test_rehearse_live_path_then_replay(small_plan, tmp_path, monkeypatch) -> None:
    # A stub stands in for the provider; the recorder forwards to it exactly as it would to Groq.
    upstream = Recorder(responder=StubModel(pick_by_keywords("plan-checkpoints", ["rollout", "plan", "checkpoint"])))
    url = upstream.start()
    try:
        from rehearsal.providers import Target

        report = rehearse(small_plan, target=Target("custom", url, "stub-model", "k"), out_dir=tmp_path / "runs")
    finally:
        upstream.stop()

    by_id = {c.id: c for c in report.cases}
    assert by_id["billing-rollout"].picked is True and by_id["billing-rollout"].trigger_ok
    assert by_id["learn-rust"].picked is False and by_id["learn-rust"].trigger_ok is False  # a miss
    assert by_id["standup"].picked is False and by_id["standup"].trigger_ok                 # a correct skip
    assert report.score.trigger_accuracy == pytest.approx(2 / 3)

    # The finding: OpenMinion stores the whole recipe but delivers only the start of it.
    assert report.load.units_stored == report.load.units_total == 8
    rollout = by_id["billing-rollout"]
    assert rollout.snippet_truncated and rollout.delivery_ratio is not None and rollout.delivery_ratio < 0.5
    assert rollout.checks is not None and len(rollout.checks) == 3  # the typed judge graded every check
    assert rollout.purposes.get("skill_selection") == 1
    assert not rollout.answer.startswith("rehearsal-actor:")
    assert report.verdict == "FAIL"
    assert report.recording and json.loads(open(report.recording).readline())["meta"]["model"] == "stub-model"
    cfg = json.loads((Path(report.run_dir) / "workspace" / "home" / ".openminion" / "agents.json").read_text())
    conn = next(iter(cfg["agents"]["rehearsal-actor"]["model_connections"].values()))
    assert conn["provider_config_overrides"]["timeout_seconds"] == 300          # outlasts the recorder's retries
    assert cfg["providers"][conn["provider"]]["timeout_seconds"] == 300
    saved = open(report.recording).read()
    assert "{REHEARSAL_SANDBOX}" in saved            # OpenMinion's "cwd: ..." line, scrubbed
    assert str(Path.home()) not in saved and "rehearsal-sandbox-" not in saved

    again = rehearse(small_plan, replay=report.recording, out_dir=tmp_path / "runs")
    assert again.mode == "replay"
    assert again.replay_matches is True and again.replay_differences == []
    assert [(c.id, c.picked, c.delivery_ratio) for c in again.cases] == [(c.id, c.picked, c.delivery_ratio) for c in report.cases]
    assert again.score.checks_passed == report.score.checks_passed


def test_check_without_a_key(tmp_path) -> None:
    from conftest import EXAMPLES

    report = check_skills([EXAMPLES / "skills" / "plan-checkpoints", EXAMPLES / "skills" / "release-notes"],
                          out_dir=tmp_path / "checks")
    plan, notes = report.skills
    assert plan.picked and plan.snippet_truncated and plan.delivery_ratio < 0.5
    assert plan.load and plan.load.portable_ok is False and "portable.name_invalid" in plan.load.portable_errors
    assert any("when_to_use" in w for w in plan.load.plain)
    assert plan.picker_view.startswith("id=plan-checkpoints |") and "summary=" in plan.picker_view
    assert plan.picker_sees == {"description": False, "when_to_use": False}
    assert notes.picked and notes.load and notes.load.units_total == 4
