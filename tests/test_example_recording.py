"""The committed recording of a real rehearsal (Cerebras, gpt-oss-120b): safe to share, and replayable."""

import json
import re
from pathlib import Path

import pytest

from rehearsal.runner import rehearse

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "examples" / "rehearsals" / "plan-checkpoints.yaml"
RECORDING = ROOT / "examples" / "recordings" / "plan-checkpoints.jsonl"

needs_recording = pytest.mark.skipif(not RECORDING.exists(), reason="no committed recording yet")


@needs_recording
def test_recording_holds_no_key_and_no_local_paths() -> None:
    text = RECORDING.read_text(encoding="utf-8")
    assert not re.search(r"csk-[A-Za-z0-9]{8,}", text)          # Cerebras keys start with csk-
    assert "Bearer " not in text and "Authorization" not in text
    assert str(Path.home()) not in text and "/Users/" not in text
    assert "rehearsal-sandbox-" not in text and "/var/folders/" not in text
    assert "{REHEARSAL_SANDBOX}" in text                         # the sandbox path, scrubbed


@pytest.mark.slow
@needs_recording
def test_recording_replays_to_the_recorded_result(tmp_path) -> None:
    meta = json.loads(RECORDING.read_text(encoding="utf-8").splitlines()[0])["meta"]
    report = rehearse(PLAN, replay=RECORDING, out_dir=tmp_path / "runs")
    assert report.mode == "replay" and report.provider == f"replay of {meta['provider']}"
    assert report.replay_matches is True, report.replay_differences
    assert report.verdict == meta["result"]["verdict"]
