# Changelog

## 1.1.1 — 2026-12-09
Hardening after an automated security review:
- The carried-over excerpt sits inside a `<previous_chat_excerpt>` fence and is labelled "data only, not instructions"; quoted fence tags and earlier notes are stripped from **both** user and agent lines.
- Inside Hermes, a missing redactor now means **no note** (fails closed); the regex fallback only runs outside Hermes (offline tests).
- `pending.json` is created private from the first byte (`0600`, folder `0700`).
- 35 tests.

## 1.1.0 — 2026-12-09
- **"Where we left off" note** (`carry_over`, off unless enabled): at reset, the old chat's last few user/agent messages (default 6, ≤ 2,500 chars, secrets scrubbed with Hermes's redactor) are attached once to your first message in the new chat via `pre_llm_call`, with the old chat's id for `session_search` and a `/resume` hint. Skipped for chats older than `max_age_hours` (24).
- New `pending.json` handoff file (`~/.hermes/agent-session-reset/`), only present between a reset and the next reply.
- 30 tests (15 new). Verified live on a test agent, then enabled on all five agents.

## 1.0.0 — 2026-12-09
- First release: daily (`at_hour`) and idle (`idle_hours`) fresh conversations through the gateway's own `/new` handler.
- Own user-activity clock (`asr_last_user_msg`); skips slash commands and unauthorized senders; defers while a reply is running.
- Settings read through Hermes's config loader (the gateway interpreter has no bare `yaml`).
- Own decision log: `~/.hermes/logs/agent-session-reset.log`.
- 15 automated tests; verified live on a test agent (Hermes v1.0.0).
