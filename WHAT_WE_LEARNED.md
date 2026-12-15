# What we learned

1. **"The skill was selected" is not "the skill was used".** In every check, OpenMinion stored the
   whole recipe and, once the picker chose the skill, delivered it. The loss happens in between: in a plain SDK
   turn the selected skill is rendered into a small, fixed budget, so the model sees the summary and
   the first step or so. A skill author has no signal that this happened; `skill test` passes and the
   agent answers confidently. You only see it by looking at what the model was actually sent.

2. **Watch the wire, not the result object.** The SDK result says how many calls of each kind
   happened (`skill_selection: 1`) but not what was chosen or delivered. A 200-line local proxy
   between the runtime and the provider answered every question we had, and the same recording
   doubles as a replayable fixture, so the rehearsal can be re-run in CI with no key and no cost.

3. **Write skills for the budget.** Until the snippet budget changes, what reaches the model is,
   in order: a header, the Skill Card / Summary section, then the Procedure, cut at ~150 tokens.
   So: put the non-negotiable rules in the Skill Card, keep steps short, and do not rely on a
   separate "Checks" section being seen at answer time. Live, that helped only partly: the two rules
   `plan-checkpoints` repeats in its Skill Card reached the model and were followed in 2 of 7 answers;
   the one it does not repeat ("2–5 checkpoints") was followed in none.

4. **The front matter you write is not all the front matter that is read.** `description` and
   `when_to_use` are natural places to say when a skill applies, but the picker is shown the name,
   the Skill Card summary, tags and tools (`description` only stands in when there is no Skill Card).
   Trigger phrases belong in the Skill Card's `**Triggers:**` line, which does reach the picker.

5. **Grading must not see the thing being graded.** A judge agent in the same OpenMinion home would
   be offered the skill under test. A separate profile with an empty `skill_catalog` keeps grading
   clean, and we verified it: zero picker calls, no skill text in the judge's prompt.

6. **Free tiers and agent runtimes.** One OpenMinion request is ~8,700 prompt tokens even with memory
   off (provider-reported, live). Groq's free tier allows 8K tokens per minute for `gpt-oss-20b`, so
   every answer turn is rejected before it starts; Cerebras' free trial works with calls paced 15 s
   apart. Watch the timeouts too: OpenMinion gives a model request 60 s by default, less than a
   provider's back-off, so it re-sends while the first request is still waiting. Rehearsal raises that
   to 300 s in its throwaway home and stops its own retries at 200 s.

7. **Pin and say so.** The picker and the snippet are recognised by OpenMinion 0.1.26's own prompt
   wording. That is brittle by nature, so it lives in one small module (`observe.py`), the version is
   pinned in `pyproject.toml`, and every report records the OpenMinion version it ran against.

8. **Check what the user saw, not only what the model said.** In 6 of 24 live turns the model wrote a
   full answer and OpenMinion showed a canned "please restate the task" line instead, while
   `run_state` said `completed`. Comparing the model's `respond` call with `result.text` was the only
   way to notice. Typed output needs the same care: in 2 of 9 gradings OpenMinion swapped the judge's
   valid verdicts for a canned "closure judgment unavailable" line.

9. **Claim conservatively.** Our first version said the model "failed exactly the checks it never saw".
   It was wrong: the Skill Card repeats two of those checks in other words. Now a check only counts as
   "never reached the model" if not even its words arrived, and the report shows exactly what the model
   received, so anyone can check. Recordings make such corrections cheap: we first blamed the judge
   failures on a known truncation bug (#720); replaying the recording showed OpenMinion's own message
   and telemetry, and the recorded reply then reproduced the real cause offline: a decoder bug (#1087).

10. **A live run is a sample.** The same plan gave 7, 8 and 7 right picks, and 3, 1 and 2 swapped
    answers, over three runs. A recording makes one run repeatable, not representative: rehearse more
    than once before trusting a borderline verdict.
