# Demo script (about 3 minutes)

Record the terminal at a readable font size, about 140 columns wide. Each scene lists what to type and what to say.

**0:00 — The problem (20 s).**
Show `examples/skills/plan-checkpoints/SKILL.md` (OpenMinion's own example): five steps, three checks.
Say: "Skills are recipes for agents. Before I switch one on, I want to know three things: does the
agent pick it at the right moments, does the whole recipe reach the model, and does the answer follow it."

**0:20 — Free check, no key (35 s).**
```bash
rehearse check examples/skills/plan-checkpoints
```
Point at "stored 8/8" vs "reached model 12% (cut off)", then the list: ✗ for Steps 2–5 and the
"2–5 checkpoints" check, ≈ for the two checks that arrive only because the Skill Card repeats them.
Say: "OpenMinion stores the whole recipe, but the model only gets the start of it."

**0:55 — The same on every official example (15 s).**
Open `docs/sweep-openminion-examples.md`. Say: "Across the 23 skills OpenMinion ships, the model gets
about 150 tokens of the skill, whatever its size."

**1:10 — A real rehearsal, replayed with no key (70 s).**
```bash
rehearse replay examples/rehearsals/plan-checkpoints.yaml examples/recordings/plan-checkpoints.jsonl
```
Say: "This is a recording of a live run on Cerebras. Replaying it runs OpenMinion for real against the
recorded model replies." Point at:
- the header: "same result as the recorded run ✓";
- **picked**: 7 of 8 right; the miss is a request the skill's `when_to_use` covers, which the picker never sees;
- **answer shown: canned reply** for two cases. Say: "The model answered, but OpenMinion swapped its
  answer for 'please restate the task', and the SDK still says completed. Rehearsal catches it and
  grades what the model actually wrote.";
- **checks passed** and the warnings: "2–5 checkpoints" failed in every answer, and it never reached the model.

**2:20 — How it works (25 s).**
Show the diagram in `docs/SDK_WORKFLOW.md`: throwaway OpenMinion home, recorder, `Agent` for the
actor, `Agent[str, JudgeReport]` for the judge, skill ingest/admit.

**2:45 — Close the loop (15 s).**
```bash
rehearse admit .rehearsal/runs/<the run you just replayed>/report.json
```
It refuses: the rehearsal failed. Say: "Only a passing rehearsal can switch a skill on, and its report
becomes the verification evidence."
