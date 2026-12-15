# Release notes — `rehearsal`

## v0.1.0 (2026-12-15)
- First release for Cortensor Hackathon #5, built on `openminion==0.1.26` (Python 3.11+).
- `rehearse check`: free, key-free check of what OpenMinion keeps from a SKILL.md and how much of it reaches the model.
- `rehearse init` / `run` / `replay`: practice plans, live rehearsals through the SDK `Agent`, a typed judge
  (`Agent[str, JudgeReport]`), a recording proxy with pacing and retries, and key-free replay.
- `rehearse admit`: switches a skill on in your OpenMinion only with a passing report as verification evidence.
- `rehearse ping`: checks a provider key and model with one small call before a live run.
- Catches OpenMinion replacing the model's answer with a canned reply, grades what the model actually wrote, and
  reads a typed judge's verdicts from the model's reply when OpenMinion drops them.
- Recordings are scrubbed of local paths and carry the run's result, so `replay` confirms it reproduces it. A live
  Cerebras `gpt-oss-120b` run is included: `examples/recordings/plan-checkpoints.jsonl`.
- Sweep of OpenMinion's 23 example skills (`scripts/sweep_openminion_examples.sh`), findings in `docs/FINDINGS.md`.
