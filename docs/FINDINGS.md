# Findings — OpenMinion 0.1.26

What Rehearsal found while testing OpenMinion's skills building block. "New" means we found no
matching report among OpenMinion's 355 issues on 13 Dec 2026. Each finding has reproduction steps.
Filed upstream on 15 Dec 2026: F1 as openminion#1184, F2 as #1185, F3 as #1186 and F4 as #1187; the live
numbers for F6 were added to #719 (links at the end).

Two sources:

- **Sweep (no key):** `scripts/sweep_openminion_examples.sh` runs `rehearse check` over the 23 example
  skills OpenMinion ships (commit `737d479`, 10 Dec 2026) against the `openminion==0.1.26` package.
  Table: [sweep-openminion-examples.md](sweep-openminion-examples.md).
- **Live rehearsals:** three runs of `examples/rehearsals/plan-checkpoints.yaml` (8 practice requests:
  4 should use the skill, 4 should not) on Cerebras `gpt-oss-120b`, 14–15 Dec 2026: 24 turns in all.
  Run 3's recording is in the repo; `rehearse replay examples/rehearsals/plan-checkpoints.yaml
  examples/recordings/plan-checkpoints.jsonl` re-runs it through OpenMinion with no key and confirms
  the same result.

## Live rehearsals at a glance

| | run 1 | run 2 | run 3 (recording in the repo) |
|---|---|---|---|
| picked at the right times | 7 of 8 | 8 of 8 | 7 of 8 |
| what reached the model when the skill was picked | Skill Card + Step 1 of 5 | same | same |
| answers OpenMinion replaced with a canned reply | 3 of 8 | 1 of 8 | 2 of 8 |
| skill checks passed (answers the model wrote) | 1 of 3 | 1 of 9 | 2 of 9 |
| prompt tokens per request (provider-reported) | ~8,600 | ~8,800 | ~8,800 |
| calls the provider throttled (429, retried) | 0 of 25 | 2 of 31 | 1 of 25 |

Runs 1 and 2 used earlier builds of Rehearsal, and what they got wrong is how the tool improved: run 1
graded OpenMinion's canned reply where it had replaced an answer, so its two other gradings are left
out above. Run 2 lost one judge verdict to the same replacement and one to a timeout; the first is
counted above, read from the judge model's own reply. Both problems are fixed (see F6), and run 3
used the final build.

## F1 — A selected skill reaches the model cut to its first ~150 tokens; its Checks section never does (new; filed as openminion#1184)

**What happens.** In a plain SDK turn (`Agent.run`) where the picker selects one skill, the model
request carries a `[SKILL SNIPPET]` block made of a short header, the skill's Summary / Skill Card,
then the start of its Procedure, ending in `[truncated]`. OpenMinion *stores* the whole recipe
(`openminion skill show <id>` lists every step under `snippets.plan` and the checks under
`snippets.verify`), but what reaches the model is capped.

**Evidence (sweep).**
- 21 of 23 skills arrive cut off. The delivered block is 115–163 tokens (median 146) whatever the
  skill's size (130 to ~2,321 tokens); `blockchain-evm` delivers 152 of ~2,321.
- 27 of 159 recipe parts (17%) reach the model word for word; the median skill delivers 15%; 9 skills
  deliver none.
- **0 of 55 checks** reach the model word for word, across the 20 skills that have checks. 7 arrive only
  in other words, in the 4 skills whose Skill Card restates them; the other 48 never arrive in any form.
  One of the 7 shows the limit of that route: `cli-chat-smoke-debug`'s card says "Follow 5-step
  checklist", and the model gets that rule but only the title of Step 1.
- `plan-checkpoints`: OpenMinion stores per-mode snippets of ~134 (act), ~175 (plan) and ~92 (verify)
  tokens; the model receives the header, the Skill Card and Step 1 of 5.

**Evidence (live).** In all three runs, every request that picked the skill delivered the same block:
header, Skill Card, Step 1 of 5, `[truncated]` (~150 tokens). The one check whose words never reached
the model, "Contains 2-5 checkpoints", failed in all 7 graded answers the model wrote; their plans had
7 to 19 checkpoints. The Skill Card's "Hard rules" line repeats the other two checks in other words
("each task has Action + Verify; end with Next action"), so those did arrive, yet each passed in only
2 of the 7 answers. Delivery is necessary, not sufficient.

**Reproduce.**
```bash
pip install -e .        # this repo; pins openminion==0.1.26
rehearse check examples/skills/plan-checkpoints
# stored 8/8 · reached model 12% (cut off), with the list of steps and checks that never arrived
```
The throwaway OpenMinion home is kept next to the report the check prints (`<run folder>/workspace`);
`OPENMINION_HOME=<run folder>/workspace/home OPENMINION_DATA_ROOT=<run folder>/workspace/data openminion skill show plan-checkpoints`
shows every step stored.

**Where the cap comes from (our reading of the 0.1.26 source).**
`modules/context/retrieval/materials.py` → `resolve_skill_snippet()` renders each selected skill with
`max_tokens = max(80, skills_tokens // len(skill_refs))`. `skills_tokens` comes from the context
budget presets in `modules/context/schemas/budgets.py` (between 40 and 250; the `decide` preset is
120) and is raised only in `act` (≥ 240) and `plan` (≥ 320) modes by
`modules/context/pack/budgeting.py` → `_apply_mode_budget_bias()`. Selecting two or more skills
divides it further. We found no configuration key or environment variable that changes it.

**Why it matters.** Steps after the first and the Checks section are invisible to the model, while
`skill test` passes and the run result looks normal. Authors cannot see the loss. Rules survive only
if the skill repeats them in its Skill Card, and only in that card's words.

**Suggested fix.** (1) Size the per-skill budget from the selected skill's stored snippet (or make
`skills_tokens` configurable per agent); (2) include the verification rules in the snippet used for
answering; (3) at minimum, report it: `skill_snippet_truncated`, stored vs delivered size, in run
metadata.

## F2 — `openminion skill test` reports "passed" when the portable-format check fails (new; filed as openminion#1185)

**What happens.** `skill test` returns `outcome: "passed"` while
`bundle_results[0].portable_conformance` is `{"ok": false, "errors": ["portable.name_invalid"]}`.
In the sweep, **21 of 23** of OpenMinion's own example skills fail the portable check
(`portable.name_invalid` ×18; `front_matter_required` + `name_required` + `description_required` ×3),
and `skill test` reports every one of them as **passed**.

**Reproduce.**
```bash
openminion skill test examples/skills/plan-checkpoints   # outcome: passed
# ...report.bundle_results[0].portable_conformance: {"ok": false, "errors": ["portable.name_invalid"]}
```
(`--require-portable` turns it into a failure, but the default run says "passed".)

**Suggested fix.** Show portable-format errors in the summary and outcome (e.g. `passed_with_warnings`),
or default `--require-portable` on for skills that declare Agent Skills front matter.

## F3 — The picker is never shown `description` or `when_to_use` (new; filed as openminion#1186)

**What happens.** The picker prompt lists each skill as `id | canonical_name | name | summary | tags | tools`.
`summary` is the Skill Card / Summary section. The front-matter `description` is not shown, and
`when_to_use`, the natural place to say when a skill applies, is dropped at ingest as an unknown key.
In the sweep, `when_to_use` is dropped at ingest in **14 of 23** example skills (`unknown_front_matter_key`),
along with `scopes_required` (13) and `outputs` (13); 14 skills also get `h2_flattened_into_parent` warnings.
What the picker is actually shown, per skill, is in the sweep table. The front-matter `description`
appears for **2 of 20** skills that have one, both without a Skill Card (it stands in as the summary).
`when_to_use` text appears for **1 of 14**, only because that skill repeats the same phrases in its Skill
Card's `**Triggers:**` line.

**Live.** The picker missed `weekend-rust` ("Lay out how I should learn enough Rust this weekend to build
a small CLI tool, with ways to check I'm on track") in 2 of 3 runs. The skill's `when_to_use` covers it
("Task is multi-step and needs tracking"); the picker is shown only the Skill Card's goal and triggers
("Implementation planning, decomposition, execution tracking"). It made no false picks in 12
should-skip decisions, and chose the neighbouring `meeting-notes` and `release-notes` skills for their
own requests.

**Reproduce.** `rehearse check <skill> --markdown out.md` records exactly what the picker is shown,
per skill (see the per-skill sections of the sweep table).

**Suggested fix.** Read `when_to_use` into the catalog entry the picker sees, and show `description`
next to the Skill Card summary rather than only in its place; or update the examples to keys OpenMinion
reads, and warn louder at ingest.

## F4 — The SDK result does not say which skill was picked (new; filed as openminion#1187)

**What happens.** `AgentRunResult.metadata["llm_call_counts_by_purpose"]` shows
`"skill_selection": 1`, but neither the result nor the session timeline records which skill ids
were selected, why, or how much of each was delivered. Rehearsal has to read the model traffic to find out.

**Suggested fix.** Add `selected_skill_ids`, `skill_selection_mode` / `reason` and the delivered
snippet size to run metadata and the timeline.

## F5 — Run metadata values are JSON strings (minor)

`result.metadata["llm_call_counts_by_purpose"]`, `["llm_usage_coverage"]` and others are JSON
*strings*, not dicts, so `metadata[...]["skill_selection"]` fails. Rehearsal decodes them.

## F6 — A valid answer is swapped for a canned reply when the model's `task_update` has no `objective` (known: #719, #895; the live numbers are ours)

Known upstream as openminion #719 ("An invalid optional task_update on a first turn ends it with
'Please restate the current task'") and #895 (task-context preflight discards a turn's tool calls and
returns a canned clarify). What the live runs add: how often it happens with a popular open model and its exact
trigger, plus a recording that replays it with no key. The schema cause below was first reported on
#719 (7 Dec) and confirmed there by a maintainer; we added our numbers there on 15 Dec.

**What happens.** On the answer turn the model calls OpenMinion's `respond` tool with its answer and a
`task_update`. When that `task_update` starts a task (`"operation": "start"`) without an `objective`,
OpenMinion drops the whole reply and returns "I could not safely update the task conditions. Please
restate the current task and its required conditions." `AgentRunResult.run_state` is `completed` and
nothing is raised, so an app cannot tell its user got a canned line instead of an answer.

**Evidence (live, 24 turns).** 6 answers were replaced (3, 1 and 2 per run), on should-use and
should-skip requests alike; the discarded answers were complete, 237 to 4,137 characters. All 6
replaced replies carried `task_update: {"operation": "start", "expected_revision": 0, "user_quote": …}`
with no `objective`; all 16 answers that got through included one.

**Likely cause** (first reported on #719). In the `respond` schema OpenMinion sends to the model, `task_update.required` is
`["operation", "expected_revision", "user_quote"]`. `objective` is optional in the schema; only the
description says "start/replace requires a resolved objective". A model that follows the schema may
leave it out.

**Typed agents fail differently (known: #1087; our evidence is on #1170).** The judge is
`Agent(output_type=JudgeReport)` with instructions that end "Return JSON only, matching the schema." In 1 of
3 gradings in runs 2 and 3, the judge model's reply was valid `JudgeReport` JSON, and the closure judge
returned it as a string in `final_answer`. OpenMinion's argument decoder (`_decode_bridge_json_like`)
turned that string into a dict, so `ClosureJudgment` failed (`final_answer: Input should be a valid
string`); the turn ended with "[act] closure judgment unavailable; turn marked unverified and stopped. …"
and `Agent.run` raised `AgentOutputValidationError` on that text (telemetry:
`brain.closure_gate.invalid_structured_output`, then `brain.fail_closed.judge_invalid_output`). The
recorded reply reproduces it offline; details in [our comment on #1170](https://github.com/openminion/openminion/issues/1170#issuecomment-7735945594). We first put it down to
#720 (a truncated copy), then to #1170's raw-JSON instructions, until the recording showed the cause.

**Suggested fix.** Make `objective` required for `start`/`replace` in the schema (or split the
operations); keep the answer and drop or repair an invalid `task_update` rather than discarding the
reply; at minimum, report the replacement in run metadata.

**How Rehearsal handles it.** It compares the `answer` in the model's last `respond` call with
`result.text`, marks the case "canned reply" with the reason, grades what the model wrote, and lists
it as an OpenMinion problem rather than the skill's. When the judge's verdicts are dropped, it reads
them from the judge model's reply in the recording.

**Reproduce.** `rehearse replay examples/rehearsals/plan-checkpoints.yaml examples/recordings/plan-checkpoints.jsonl`
shows "canned reply" for `onboarding-redo` and `release-notes`; the recording holds the model's original
`respond` calls.

## Already known (seen again, not counted as ours)

- openminion#1022: `result.text` is prefixed with the agent's name ("rehearsal-actor: …").
- openminion#811: long `Agent(instructions=…)` is truncated silently. We kept judge instructions short.
- openminion#1074: one-line turns send very large prompts. Measured from the provider's usage in the live
  runs: ~8,600–8,800 prompt tokens per request (the picker ~500, the answer turn ~8,000) with memory off.
- openminion#719, #895: see F6.
- openminion#1087 (cause) and #1170 (symptom): "closure judgment unavailable" when the closure judge's
  `final_answer` is JSON; seen in the judge (see F6).

## Filed upstream (15 Dec 2026, as Nailer)

- F1: [openminion#1184](https://github.com/openminion/openminion/issues/1184): a selected skill reaches the model cut to ~150 tokens; its Checks section never arrives
- F2: [openminion#1185](https://github.com/openminion/openminion/issues/1185): `skill test` reports "passed" while `portable_conformance.ok` is false
- F3: [openminion#1186](https://github.com/openminion/openminion/issues/1186): the picker never sees `description` or `when_to_use`
- F4: [openminion#1187](https://github.com/openminion/openminion/issues/1187): `AgentRunResult` does not say which skill was selected (enhancement)
- F6: [live numbers added to #719](https://github.com/openminion/openminion/issues/719#issuecomment-7735757067)

- F6, typed judge: [evidence on #1170](https://github.com/openminion/openminion/issues/1170#issuecomment-7735945594): the recorded request/response, schema and manifest, plus an
  offline check showing #1087's decoder breaks the closure judge's `final_answer`
