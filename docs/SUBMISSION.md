# Submission drafts (not sent; for the owner to post)

Nothing here has been posted. Fill the TODOs, then post them yourself or say "go" for each one.

## Checklist (from the Hackathon #5 rules and earlier submissions)

- [x] Public repo created and pushed (https://github.com/Nailer/rehearsal), `PROJECTS.yml` author + repository filled in
- [ ] Starred and forked `openminion/openminion`; followed `openminion` and `cortensor` on GitHub (owner's account)
- [x] Live rehearsals with a real model: three runs on Cerebras `gpt-oss-120b`; run 3's recording is in `examples/recordings/` and replays to the same result
- [ ] Demo video, 1–5 minutes (script: `docs/DEMO.md`), uploaded and linked
- [x] Issues filed upstream for the new findings: [#1184](https://github.com/openminion/openminion/issues/1184), [#1185](https://github.com/openminion/openminion/issues/1185), [#1186](https://github.com/openminion/openminion/issues/1186), [#1187](https://github.com/openminion/openminion/issues/1187), plus live numbers on [#719](https://github.com/openminion/openminion/issues/719#issuecomment-7735757067) and evidence on [#1170](https://github.com/openminion/openminion/issues/1170#issuecomment-7735945594) (15 Dec, as Nailer)
- [ ] PR to `cortensor/community-projects` adding `apps/rehearsal/`
- [ ] DoraHacks BUIDL submitted (deadline: 18 Dec 2026, Pacific time)
- [ ] Decide how to disclose AI assistance (this project was built with Claude Code)

## PR to cortensor/community-projects

**Title:** `[Hackathon #5] feat(apps): add rehearsal (v0.1.0, MIT, openminion==0.1.26)`

**Body:**

```markdown
## Summary
Adds **`rehearsal` (`v0.1.0`, MIT)** under `apps/rehearsal/` for **Cortensor Hackathon #5**: dress rehearsals for
OpenMinion agent skills. It plays practice requests through a real OpenMinion `Agent` and reports whether the skill
was picked at the right moments, how much of its recipe actually reached the model, and whether the answers followed
it (graded by a typed `Agent[str, JudgeReport]`). Every model call is recorded for key-free replay, and
`rehearse admit` switches a skill on only with a passing report as its verification evidence.

- **Public repo:** https://github.com/Nailer/rehearsal
- **Demo video:** TODO-video-url
- **OpenMinion SDK:** `openminion==0.1.26` (Python 3.12, macOS)
- **Tests:** 30 passing (`pytest`), 5 of them through the real OpenMinion runtime (including a replay of the saved live run)
- **Live runs:** Cerebras `gpt-oss-120b`, three rehearsals of 8 practice requests (24 turns); run 3 is in
  `examples/recordings/plan-checkpoints.jsonl` and replays with no key to the same result (verdict FAIL, explained below)

## Headline findings
- **The model gets ~150 tokens of a selected skill.** OpenMinion stores the whole recipe, but in a plain SDK turn
  the model receives the Skill Card and the first step, then `[truncated]`: across the 23 example skills OpenMinion
  ships, 21 are cut off and their Checks sections never arrive. Live, the one check that never reached the model
  failed in all 7 graded answers. Filed as openminion#1184.
- **OpenMinion swapped 6 of 24 live answers for a canned "please restate the task" reply** while reporting the
  turn as completed. Every swap had a `task_update` without `objective`, which the tool schema marks optional
  (known: #719, #895). Rehearsal detects it, grades what the model wrote, and reads the judge's verdicts from the
  model's reply when OpenMinion drops them (#1087).
- `skill test` says "passed" for 21 example skills that fail its own portable-format check, and the picker never
  sees `description` or `when_to_use` (filed as #1185, #1186; plus #1187 to name the selected skill in the result).
  Details and reproduction steps: `docs/FINDINGS.md`.

## Hackathon #5 checklist
- [ ] Starred & forked `openminion/openminion`, followed `openminion` + `cortensor`
- [x] Uses `openminion==0.1.26` as the core runtime: `Agent`, `agent_id` profiles + `skill_catalog`, typed
      `output_type`, `approval_callback`, `ProviderError`/`TurnTimeoutError`/`AgentOutputValidationError`, run
      metadata/stats, `openminion setup`, skill `test`/`ingest`/`admit`/`show`, LLM skill selection
- [x] `BUILDING_BLOCKS_TESTED.md`, `WHAT_WE_LEARNED.md`, `docs/SDK_WORKFLOW.md`, `docs/FINDINGS.md`
- [x] `README.md` with setup and run steps, one working example (`examples/rehearsals/plan-checkpoints.yaml`)
- [x] `PROJECTS.yml`, `STATUS.md`, `RELEASE.md`, `LICENSE` (MIT)
- [x] No secrets committed (keys are read from `.env`, which is git-ignored, and never written to recordings)

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

## DoraHacks BUIDL description

**Name:** Rehearsal

**One-liner:** Dress rehearsals for OpenMinion agent skills: does the agent pick the skill, get the whole recipe, and follow it?

**Description:**

Rehearsal gives OpenMinion agent skills a dress rehearsal before you switch them on. It plays practice
requests (some that should use the skill, some that should not) through a real OpenMinion `Agent`, records
every model call, and answers three questions: does the agent pick the skill at the right moments, does the
whole recipe reach the model, and do the answers follow the skill's own checks (graded by a typed judge agent)?
It prints a scorecard, keeps a recording anyone can replay with no key, and switches a skill on only with a
passing report as its verification evidence.

What it found on `openminion==0.1.26`: the model receives only ~150 tokens of a selected skill, so steps after
the first and the Checks section never arrive (21 of the 23 example skills OpenMinion ships are cut off); and in
live runs on Cerebras `gpt-oss-120b`, OpenMinion swapped 6 of 24 answers for a canned reply while reporting
success. Both come with reproduction steps and a replayable recording.

Links: repo https://github.com/Nailer/rehearsal · demo video TODO-video-url · community-projects PR TODO-pr-url
