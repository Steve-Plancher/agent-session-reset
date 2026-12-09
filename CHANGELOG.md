# Changelog

## 1.0.0 — 2026-12-09
- First release: daily (`at_hour`) and idle (`idle_hours`) fresh conversations through the gateway's own `/new` handler.
- Own user-activity clock (`asr_last_user_msg`); skips slash commands and unauthorized senders; defers while a reply is running.
- Settings read through Hermes's config loader (the gateway interpreter has no bare `yaml`).
- Own decision log: `~/.hermes/logs/agent-session-reset.log`.
- 15 automated tests; verified live on a test agent (Hermes v1.0.0).
