# agent-session-reset

**A small Hermes Agent plugin that gives your agents a fresh conversation every morning, or after a quiet spell, so they stay fast and focused, with no outside code and no timers.**

> 📖 **Read first:** [What it does](#what-it-does) · [Why it exists](#why-it-exists) · [Install](#install) · [Settings](#settings) · [Check it works](#check-it-works) · [Uninstall](#uninstall)

---

## What it does

When you message one of your Hermes agents (Telegram, Discord, …), this plugin looks at that chat **before the agent sees your message**:

| Situation | What happens |
|---|---|
| Your last message was **before 4 AM today** (first message of the day) | 🌅 Fresh conversation, then your message is answered in it |
| You've been **quiet for 6 hours** or more | 🌙 Fresh conversation, then your message is answered in it |
| You're mid-conversation | Nothing changes |
| The agent is **still writing a reply** | Waits: never cuts a reply off |
| A slash command (`/status`, `/new`, …) | Ignored: commands aren't conversation |
| Someone the agent doesn't accept messages from | Ignored: they can't reset your chats |

A "fresh conversation" is exactly what typing `/new` does. Your agent **keeps** its long-term memory, notes, skills, files and scheduled jobs; only the running chat transcript starts over.

---

## Why it exists

Hermes Agent v1.0.0 removed built-in timed resets (`session_reset` is now ignored). Without them, a chat **never ends**: every reply re-sends the whole history to the model.

Measured on this homelab, 2026-12-09:

| | Long, never-reset chat | Fresh chat |
|---|---|---|
| Main agent's Telegram chat | 223 messages, ~212,000 characters, running since Dec 4 | — |
| Model time per step | ~7 s | ~3 s |
| First words on screen (with streaming) | slower | ~1.5 s |

Long chats are **slower**, use more of the shared ChatGPT plan, and drift (old, finished topics keep influencing new answers). A daily fresh start fixes all three.

### Why this approach is a good one

- **Uses Hermes's own `/new` path.** The reset goes through the gateway's real reset handler, so everything a normal `/new` cleans up (running state, cached agent, per-chat overrides, background work tied to the old chat) is cleaned up the same way. Nothing is copied or reimplemented.
- **No timers, no background writes.** It only acts when *you* send a message. An idle agent does nothing at all.
- **Can't be fooled by background activity.** It keeps its own "last real message from you" clock in the chat's metadata. Scheduled jobs and internal turns don't move it, so they can't keep a chat alive forever or trigger a reset.
- **Fails safe.** Unknown sender → no change. Reply still running → waits. Any error → logged, your message goes through on the existing chat. It can never block or drop a message.
- **Your text is never lost or misused.** It resets with the message text stripped (otherwise `/new` would title the new chat after your message), then your original message continues normally into the new chat.
- **Small and readable.** About 200 lines of Python with no dependencies beyond Hermes itself, and 15 automated tests.
- **Ours.** No third-party code runs inside agents that hold bot tokens and ChatGPT logins. (A community plugin, `hermes-session-reset-policy`, solves the same problem; we studied its design notes and wrote a smaller, self-owned version.)

---

## Install

Requirements: **Hermes Agent v1.0.0+** running as a gateway (Telegram/Discord/etc.).

1. **Copy the plugin** into the agent's plugin folder:
   ```bash
   cp -r agent-session-reset ~/.hermes/plugins/
   ```
2. **Back up the config**, then **enable the plugin and add its settings** to `~/.hermes/config.yaml`:
   ```bash
   cp ~/.hermes/config.yaml ~/.hermes/config.yaml.bak-$(date +%Y%m%d-%H%M%S)
   ```
   ```yaml
   plugins:
     enabled:
       - agent-session-reset      # add this line to your existing list

   agent_session_reset:
     enabled: true
     at_hour: 4        # local hour: first message after 4 AM starts fresh
     idle_hours: 6     # first message after 6 h of quiet starts fresh
   ```
3. **Restart the gateway:**
   ```bash
   systemctl --user restart hermes-gateway
   ```
4. **Confirm it loaded:**
   ```bash
   cat ~/.hermes/logs/agent-session-reset.log
   # ... INFO loaded (pre_gateway_dispatch hook registered)
   ```

The container/VM's timezone decides what "4 AM" means: set it with `timedatectl set-timezone America/Toronto` (or yours).

---

## Settings

All under `agent_session_reset:` in `config.yaml`. Changes apply on the next message (no restart needed).

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Master switch. `false` = plugin does nothing. |
| `at_hour` | — | Daily boundary, local hour 0–23. Leave out to disable the daily reset. |
| `idle_hours` | — | Quiet time before a reset (decimals OK, e.g. `0.5`). Leave out to disable the idle reset. |

Invalid values are ignored (that boundary is skipped), never crash anything.

---

## Check it works

Every decision is logged, one line per message, in `~/.hermes/logs/agent-session-reset.log` (max 256 KB × 2):

```
INFO keep: agent:main:telegram:dm:123… last user message 2026-12-09 03:38:19, within limits
INFO fresh conversation for agent:main:telegram:dm:123… (reason=idle, 20260908_211510_… -> 20261209_034012_…)
INFO … past idle boundary but a reply is running; deferring
```

**Quick live test:** set `idle_hours: 0.02` (72 seconds), message the agent, wait 2 minutes, message again → the log shows `fresh conversation … reason=idle`. Set it back afterwards.

**Automated tests** (fixed clocks, fake gateway; no Hermes needed):
```bash
python3 tests/test_agent_session_reset.py      # 15 passed
```

---

### Verified live (test agent, Hermes v1.0.0, 2026-12-09, `idle_hours: 0.02`)

| Message | Plugin decision | Reply time |
|---|---|---|
| Test 3, first message after restart | keep (clock started) | ~3 min: the old Sep 8 chat had to be compressed first |
| Test 4, 97 s later, test 3 still being answered | **deferred**: reply running | ~2 min (same old chat) |
| Test 5, after the agent went quiet | **fresh conversation** (`20260908_… → 20261209_…`, reason idle) | seconds |
| Test 6, 17 s later | keep (no double reset) | seconds |

---

## Uninstall

1. Remove `agent-session-reset` from `plugins.enabled` (or set `agent_session_reset.enabled: false`).
2. `systemctl --user restart hermes-gateway`
3. Optional: `rm -rf ~/.hermes/plugins/agent-session-reset`

Nothing else needs undoing: the plugin only writes one small metadata value per chat (`asr_last_user_msg`), which Hermes ignores.

---

## How it works (technical)

See [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## Status

Running daily on five Hermes agents in a home lab. Version history in [CHANGELOG.md](CHANGELOG.md).

Made by Steve Plancher.
