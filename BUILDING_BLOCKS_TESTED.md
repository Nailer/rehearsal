# Building blocks tested

OpenMinion `0.1.26` on Python 3.12, macOS. "Worked" means used in Rehearsal and covered by its tests
(`pytest`: 30 tests, 5 of them through the real OpenMinion runtime) and by three live rehearsals on
Cerebras `gpt-oss-120b` (24 turns, 81 model calls). Findings marked **new** were not in
OpenMinion's issue tracker when we searched it (355 issues, 13 Dec 2026); details and reproduction
steps are in [docs/FINDINGS.md](docs/FINDINGS.md).

| building block | how Rehearsal uses it | result |
|---|---|---|
| `Agent` + `Agent.run()` | the agent under test, one turn per practice request | worked, including 24 live turns |
| `agent_id` profiles + `skill_catalog` | three profiles in one config; judge and writer see no skills | worked; an unknown id gives an empty catalog and skips selection (verified: 0 picker calls for the judge) |
| typed `output_type` (Pydantic) | `JudgeReport` from the judge, `DraftCases` from the case writer | worked, but live it raised `AgentOutputValidationError` in 2 of 9 gradings although the model's JSON was valid: OpenMinion's argument decoder turned the closure judge's JSON `final_answer` into a dict, so the turn ended in "closure judgment unavailable" (known: #1087; our evidence is on #1170); Rehearsal reads the verdicts from the model's reply |
| `approval_callback` | allow file tools in a sandbox, deny the rest, log every request | worked |
| `ProviderError`, `TurnTimeoutError`, `AgentOutputValidationError` | per-case failure handling, one judge retry | worked |
| `AgentRunResult.metadata` / `.stats` | call counts by purpose, token usage | worked, but values are JSON strings (`llm_call_counts_by_purpose`) — minor |
| `AgentRunResult.text` | what the user sees; compared with the model's own `respond` answer | prefixed with the agent's name — known (#1022); a canned reply instead of the model's answer in 6 of 24 live turns while `run_state` said completed — known (#719, #895), measured live (F6) |
| `respond` tool (answer turn) | where the model's answer is read from | models answer through it natively or as JSON in their text, and OpenMinion accepts both; `gpt-oss-120b` used both within one run |
| task context (`task_update`) | observed, not used | a `start` without `objective` gets the whole answer replaced; the schema marks `objective` optional while its description requires it (F6) |
| provider request timeout (`timeout_seconds`) | raised to 300 s in the throwaway home | the 60 s default is shorter than a free tier's back-off, so OpenMinion re-sends a request the recorder is still retrying |
| `instructions=` | short judge/writer instructions | long instructions are silently truncated — known (#811), designed around |
| `openminion setup --provider custom-openai-compatible` | writes the throwaway config, pointed at the recorder | worked; needs `OPENAI_COMPATIBLE_API_KEY` set even for a local endpoint |
| skill `test` | structural + portable-format check | reports **passed** while `portable_conformance.ok` is false — **new**, filed as #1185 |
| skill `ingest` | stages SKILL.md | drops `when_to_use`, `scopes_required`, `outputs` from OpenMinion's own example as unknown keys — **new**, filed as #1186 |
| skill `admit` | switches the skill on with verification evidence and compare-and-swap | worked, including replacing an active version |
| skill `show` | reads the per-mode snippets OpenMinion stored | worked; shows the whole recipe *is* stored |
| LLM skill selection | the thing being rehearsed | live: 22 of 24 decisions right, no false picks; the choice is not exposed in the result or the timeline — **new**, filed as #1187 (Rehearsal reads it from the model traffic) |
| skill snippet delivery | the recipe the model actually gets | cut to the first ~150 tokens in a plain SDK turn; the Checks section never arrives (rules the Skill Card repeats do) — **new**, filed as #1184; the headline finding, the same in every live turn |
| provider presets | Cerebras / Groq / Gemini / Cortensor Portal / custom | Cerebras' free trial ran three full rehearsals at 15 s pacing (3 of 81 calls throttled, all retried); Groq's free tier (8K tokens/min) is below one answer turn (~8K prompt tokens measured) — practical note |

## Cortensor-specific

- `--provider cortensor-portal` targets Cortensor's hosted, OpenAI-compatible gateway
  (`https://api.cortensor.app/v1`, model `oss-20b`). We did not have Portal access while building;
  the preset follows OpenMinion's own `cortensor-portal` setup preset and is **untested**.
- The default live provider runs `gpt-oss-120b`, from the same open-weight family Cortensor serves
  (`gpt-oss-20b` is available through `--provider groq`).
