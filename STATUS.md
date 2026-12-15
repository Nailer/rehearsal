# Status — `rehearsal`

- **Version:** `0.1.0`
- **Repo:** https://github.com/Nailer/rehearsal (public since 15 Dec 2026)
- **Works:** `check`, `ping`, `init`, `run` (live and `--stub`), `replay`, `admit`. Verified on macOS,
  Python 3.12, `openminion==0.1.26`.
- **Live model runs:** three full rehearsals on Cerebras `gpt-oss-120b` (free trial), 14–15 Dec 2026.
  Run 3 is saved as `examples/recordings/plan-checkpoints.jsonl` and replays with no key to the same
  result. Its verdict is FAIL: the answers miss the skill's checks, mostly the one OpenMinion never
  delivers (see `docs/FINDINGS.md`).
- **Tests:** 30 `pytest` tests, 5 of them through the real OpenMinion runtime: the live-forwarding path
  with recording and replay, the key-free check, `admit` in a throwaway home, `ping`, and a replay of the
  saved live recording.
- **Cortensor Portal:** preset included (`--provider cortensor-portal`), untested without Portal access.

## Next
- Multi-turn practice requests (skills that ask a clarifying question first).
- Token-aware pacing: Rehearsal paces free tiers by requests per minute, but providers also cap tokens per minute.
- Upstream: filed openminion#1184–#1187, live numbers on #719, and evidence on #1170 pointing to #1087
  (15 Dec). Possible follow-up: a patch exposing the selected skill ids in run metadata (#1187).
