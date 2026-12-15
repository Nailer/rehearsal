# Rehearsal

[![tests](https://github.com/Nailer/rehearsal/actions/workflows/tests.yml/badge.svg)](https://github.com/Nailer/rehearsal/actions/workflows/tests.yml)

**Dress rehearsals for OpenMinion agent skills.**

A *skill* is a recipe you give an agent: a `SKILL.md` with steps and checks. Before you switch one on,
Rehearsal plays practice requests through a real [OpenMinion](https://github.com/openminion/openminion)
agent and answers three questions:

1. **Does the agent pick the skill at the right moments**, and leave it alone when it should?
2. **Does the whole recipe reach the model**, or only part of it?
3. **Does the answer follow the recipe**, judged against the skill's own checks?

It prints a scorecard, keeps a recording you can replay with no key, and can switch the skill on
with the passing report attached as evidence.

Built for Cortensor Hackathon #5 on `openminion==0.1.26`. MIT licensed.

## What it found

**Three live rehearsals** of OpenMinion's own `plan-checkpoints` skill on Cerebras `gpt-oss-120b`
(8 practice requests each, 24 turns):

- **The skill picker did well**: 22 of 24 decisions right, no false alarms. Both misses were the same
  request, one the skill's `when_to_use` covers; the picker is never shown `when_to_use`.
- **The model got the skill's summary card and Step 1 of 5, every time.** The one check that never
  reached it ("2–5 checkpoints") failed in all 7 graded answers, which had 7 to 19 checkpoints. The two
  rules the summary card repeats did arrive, and were followed in 2 of 7.
- **OpenMinion swapped 6 of 24 answers for a canned reply**, "I could not safely update the task
  conditions. Please restate the current task…", while the SDK reported the turn as completed. Every
  swapped answer had a `task_update` without `objective`; every kept one had it. This is known upstream
  (#719, #895); Rehearsal flags it and grades what the model actually wrote.
- **Typed output is hit too, differently**: in 2 of 9 gradings OpenMinion replaced the judge's valid
  verdicts with a canned "closure judgment unavailable" line (an argument-decoding bug, #1087); Rehearsal reads them from
  the judge model's own reply.

Run 3's recording is in the repo, so you can replay it with no key (see Quick start, step 2). The four new
findings are filed upstream: [#1184](https://github.com/openminion/openminion/issues/1184), [#1185](https://github.com/openminion/openminion/issues/1185), [#1186](https://github.com/openminion/openminion/issues/1186), [#1187](https://github.com/openminion/openminion/issues/1187).

**A free check** (`rehearse check`, no key) over all 23 example skills OpenMinion ships:

- **All 23 load, and OpenMinion stores their recipes**: in full for 19 of the 22 that have steps or checks
  (the other 3 lose sections OpenMinion does not read, such as "Stop Conditions").
- **But the model gets a capped excerpt.** In a plain SDK turn the chosen skill arrives as a block of
  115–163 tokens (median 146) however long the skill is, cut off with `[truncated]` in **21 of 23**:
  the largest, `blockchain-evm`, is ~2,321 tokens, and 152 of them reach the model.
- **17% of the recipe arrives word for word**: 27 of 159 steps and checks. 9 skills deliver none.
- **No check reaches the model word for word**: 0 of 55, across the 20 skills that have checks. 7 arrive
  in other words, because 4 skills restate them in their Skill Card; the other 48 never arrive in any form.
- **`openminion skill test` says "passed" for 21 skills that fail its own portable-format check.**
- **The skill picker rarely sees what authors wrote about when to use a skill**: the front-matter
  `description` is shown for 2 of 20 skills that have one (only where there is no Skill Card), and
  `when_to_use`, dropped at ingest as an unknown key in 14 skills, for 1 of 14.

Sweep table: [docs/sweep-openminion-examples.md](docs/sweep-openminion-examples.md) (reproduce with
`scripts/sweep_openminion_examples.sh`, no key, about 10 minutes) · findings with reproduction steps,
including the live runs: [docs/FINDINGS.md](docs/FINDINGS.md)

## Quick start

```bash
git clone https://github.com/Nailer/rehearsal && cd rehearsal
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

**1. Free check, no key.** What OpenMinion keeps from a skill and how much reaches the model:

```bash
rehearse check examples/skills/plan-checkpoints
```

**2. Watch a real rehearsal, no key.** The repo includes the recording of a live run
(Cerebras, `gpt-oss-120b`). Replaying it runs the real OpenMinion runtime against the recorded model
replies and checks that it reproduces the recorded result:

```bash
rehearse replay examples/rehearsals/plan-checkpoints.yaml examples/recordings/plan-checkpoints.jsonl
```

**3. Try the whole flow offline.** A built-in stub model stands in for a real one (no key, no cost;
it proves the plumbing, not the quality):

```bash
rehearse run examples/rehearsals/plan-checkpoints.yaml --stub
```

**4. Rehearse against a real model.** Copy `.env.example` to `.env` and put one provider key in it.
Check the key, the model, and that the provider accepts the requests OpenMinion sends (about a minute):

```bash
rehearse ping --provider cerebras
```

Then rehearse:

```bash
rehearse run examples/rehearsals/plan-checkpoints.yaml --provider cerebras
```

Every model call is recorded to `.rehearsal/runs/<run>/recording.jsonl` (no key, no local paths).
Replay it any time, with no key; the replay says whether it reproduced the recorded result:

```bash
rehearse replay examples/rehearsals/plan-checkpoints.yaml .rehearsal/runs/<run>/recording.jsonl
```

**5. Switch the skill on**, only if it passed, with the report as its verification evidence:

```bash
rehearse admit .rehearsal/runs/<run>/report.json
```

## Commands

| command | key needed? | what it does |
|---|---|---|
| `rehearse check SKILL…` | no | loads each skill into a throwaway OpenMinion and shows what was stored, what reached the model, load warnings and portable-format errors; `--markdown` adds exactly what the skill picker is shown |
| `rehearse ping` | yes | checks the key and model, and sends one of each kind of request OpenMinion makes (picker, answer turn with tools, classifier) |
| `rehearse init SKILL [--draft]` | only with `--draft` | writes a practice plan; `--draft` asks a model for realistic should-use / should-skip requests |
| `rehearse run PLAN` | yes (or `--stub`) | the rehearsal: picks, delivery, graded answers, cost, verdict; exit code 0 = pass, 1 = fail |
| `rehearse replay PLAN RECORDING` | no | re-runs a rehearsal from a recording and checks it reproduces the recorded result |
| `rehearse admit REPORT` | no | `openminion skill ingest` + `skill admit` in your own OpenMinion, with the report as evidence; refuses failed, stub or out-of-date reports |

## A practice plan

```yaml
skill: ../skills/plan-checkpoints
neighbors:                 # similar-topic skills, so the picker has a real choice
  - ../skills/meeting-notes
  - ../skills/release-notes
cases:
  - id: billing-rollout
    request: "We're shipping a new billing page next month. Break the rollout into stages I can tick off."
    expect: use
  - id: standup-summary
    request: "Summarize these standup notes: Ana fixed the login bug; Bo is blocked on API keys."
    expect: skip             # mentions work items, but belongs to meeting-notes
thresholds:
  trigger_accuracy: 0.8      # share of cases where the pick was right
  checks_pass_rate: 0.75     # share of the skill's checks the answers passed
```

The checks come from the skill's own `# Checks` section unless you list them in the plan.

## How it works

```
rehearse run plan.yaml
 ├─ throwaway OpenMinion home ........ openminion setup · skill test · skill ingest · skill admit · skill show
 ├─ recorder on 127.0.0.1 ............ OpenMinion's model calls go through it; the key is added on the way out
 ├─ Agent(agent_id="rehearsal-actor") ...... one SDK turn per practice request, approval callback on
 ├─ observe .......................... which skill was picked · how much recipe reached the model ·
 │                                     whether the user saw the model's answer · cost
 ├─ Agent[str, JudgeReport] .......... typed judge grades each answer against the skill's checks
 └─ scorecard ........................ report.json · report.md · recording.jsonl
```

Details, including why a recorder is needed and how the judge is kept from seeing the skill it grades:
[docs/SDK_WORKFLOW.md](docs/SDK_WORKFLOW.md).

## Providers

| `--provider` | default model | notes |
|---|---|---|
| `cerebras` (default) | `gpt-oss-120b` | free trial works; calls are paced 15 s apart (the limit is 5 requests/min) and retried when the provider is busy |
| `groq` | `openai/gpt-oss-20b` | the open model Cortensor's network serves; Groq's **free** tier allows 8K tokens/min, below one OpenMinion answer turn (~8K prompt tokens measured), so it needs a paid key |
| `cortensor-portal` | `oss-20b` | Cortensor's hosted OpenAI-compatible gateway; key from the Portal (untested: no access yet) |
| `gemini`, `openrouter`, `openai` | pass `--model` | any OpenAI-compatible endpoint works |
| `custom` | pass `--model` | with `--base-url` and `REHEARSAL_API_KEY` |

Keys are read from the environment or `.env` and only ever sent to the provider. They are never
written into OpenMinion's config or into recordings.

## Honest limits

- The stub model checks plumbing and delivery, not quality; only a real model can show whether a skill works.
- Picks and delivered recipes are recognised by OpenMinion 0.1.26's prompt wording, so the version is pinned.
- One turn per practice request; skills that need a back-and-forth are not covered yet.
- A live run is a sample, not a measurement: the same plan gave 7, 8 and 7 right picks, and 3, 1 and 2
  swapped answers, in three runs. Run it more than once before trusting a borderline verdict.
- Token counts come from the provider's `usage` when present, otherwise they are estimated (marked `~`).
- The judge is a model too: every verdict carries an evidence quote you can check.
- "Reached the model" is measured on the text: a step or check counts when its words appear in the skill
  block the model received. A rule restated elsewhere in the skill (often the Skill Card) is shown as
  "only in other words", and a failed check is only blamed on delivery when its words never arrived.

## More

- [BUILDING_BLOCKS_TESTED.md](BUILDING_BLOCKS_TESTED.md): each OpenMinion building block we used and what happened
- [WHAT_WE_LEARNED.md](WHAT_WE_LEARNED.md)
- [docs/FINDINGS.md](docs/FINDINGS.md): issues found, with reproduction steps
- [docs/DEMO.md](docs/DEMO.md): the demo script

## License

MIT. `examples/skills/plan-checkpoints/SKILL.md` is OpenMinion's own example, Apache-2.0 (see its NOTICE.md).
