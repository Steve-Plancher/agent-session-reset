<p align="center">
  <img src="docs/images/social-preview.png" alt="agent-session-reset: fresh chats every morning. Your agent still knows where you left off." width="100%">
</p>

# agent-session-reset

**A small Hermes Agent plugin that gives your agents a fresh conversation every morning, or after a quiet spell, so they stay fast and focused, and (since v1.1) hands the new chat a short "where we left off" note, so you can pick up where you stopped. No outside code, no timers.**

> 📖 **Read first:** [What it does](#what-it-does) · [Works with](#works-with-every-hermes-agent) · [Where we left off (v1.1)](#where-we-left-off-v11) · [Why it exists](#why-it-exists) · [Install](#install) · [Settings](#settings) · [Check it works](#check-it-works) · [Uninstall](#uninstall)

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

### Works with every Hermes agent

<p align="center"><img src="docs/images/compatibility.png" alt="Works with every Hermes agent: any role, any chat app, any model. Requires Hermes Agent v1.0+." width="85%"></p>

It hooks into the Hermes gateway before any app-specific code runs, so it doesn't care what your agent does, which model it uses, or which chat app you talk to it on. Tested live on Telegram.

### Where we left off (v1.1)

You worked late, went to bed, and say "let's continue" in the morning. Without help, the fresh chat has no idea what "continue" means. With `carry_over` on:

<p align="center"><img src="docs/images/how-it-works.png" alt="How it works: 1. you go quiet (after 4 AM or 6 h idle); 2. fresh chat plus a note (last few messages, secrets scrubbed); 3. pick up where you left off (it can search the old chat for details)." width="85%"></p>

1. **Just before the reset**, the plugin reads the old chat's **last few messages** (default 6, at most 2,500 characters). Tool output and images are skipped, and secrets are scrubbed with Hermes's own redactor.
2. Your **first message in the new chat** gets that short note attached once, fenced and labelled as quoted data, not instructions, (through Hermes's `pre_llm_call` hook). You never see it in the chat; only the model does. It stays part of that chat's history afterwards.
3. The note includes the **old chat's id**, so the agent can **search the old chat** with Hermes's `session_search` tool for exact details (a port number, a command, a name) instead of guessing. You can also type `/resume` to reopen the old chat in full.
4. Chats that ended more than **24 hours** ago get no note, so a week-old topic never pops up uninvited.

It costs no extra AI call: just ~2,500 characters more on the first reply of the day.

---

## Why it exists

Hermes Agent v1.0.0 removed built-in timed resets (`session_reset` is now ignored). Without them, a chat **never ends**: every reply re-sends the whole history to the model.

Measured on this homelab, 2026-12-09:

| | Long, never-reset chat | Fresh chat |
|---|---|---|
| Main agent's Telegram chat | 223 messages, ~212,000 characters, running since Dec 4 | — |
| Model time per step | ~7 s | ~3 s |
| First words on screen (with streaming) | slower | ~1.5 s |

<p align="center"><img src="docs/images/why-reset.png" alt="Why reset? Never-reset chat: about 7 s per step, 223 messages of history re-sent every reply. Fresh chat: about 3 s per step." width="85%"></p>

Long chats are **slower**, use more of the shared ChatGPT plan, and drift (old, finished topics keep influencing new answers). A daily fresh start fixes all three.

### Why this approach is a good one

- **Uses Hermes's own `/new` path.** The reset goes through the gateway's real reset handler, so everything a normal `/new` cleans up (running state, cached agent, per-chat overrides, background work tied to the old chat) is cleaned up the same way. Nothing is copied or reimplemented.
- **No timers, no background writes.** It only acts when *you* send a message. An idle agent does nothing at all.
- **Can't be fooled by background activity.** It keeps its own "last real message from you" clock in the chat's metadata. Scheduled jobs and internal turns don't move it, so they can't keep a chat alive forever or trigger a reset.
- **Fails safe.** Unknown sender → no change. Reply still running → waits. Any error → logged, your message goes through on the existing chat. It can never block or drop a message.
- **Your text is never lost or misused.** It resets with the message text stripped (otherwise `/new` would title the new chat after your message), then your original message continues normally into the new chat.
- **Continuity without the bloat.** The v1.1 note gives the new chat the last few messages, not the whole history, and points at the old chat for anything more, which the agent fetches only when it actually needs it. You get the speed of a fresh chat and the memory of a long one.
- **Small and readable.** About 400 lines of Python with no dependencies beyond Hermes itself, and 35 automated tests.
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
     carry_over:       # v1.1: "where we left off" note (optional)
       enabled: true
   ```
3. **Restart the gateway:**
   ```bash
   systemctl --user restart hermes-gateway
   ```
4. **Confirm it loaded:**
   ```bash
   cat ~/.hermes/logs/agent-session-reset.log
   # ... INFO loaded (pre_gateway_dispatch + pre_llm_call hooks registered)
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
| `carry_over.enabled` | `false` | v1.1 "where we left off" note. Leave out (or `false`) for plain resets. |
| `carry_over.messages` | `6` | How many of the old chat's last user/agent messages to carry (1–20). |
| `carry_over.max_chars` | `2500` | Size cap for the note (300–8000). Oldest lines are dropped first. |
| `carry_over.max_age_hours` | `24` | Old chats that ended longer ago than this get no note. |

Invalid values are ignored (that boundary is skipped), never crash anything.

---

## Check it works

Every decision is logged, one line per message, in `~/.hermes/logs/agent-session-reset.log` (max 256 KB × 2):

```
INFO keep: agent:main:telegram:dm:123… last user message 2026-12-09 03:38:19, within limits
INFO fresh conversation for agent:main:telegram:dm:123… (reason=idle, 20260908_211510_… -> 20261209_034012_…)
INFO … past idle boundary but a reply is running; deferring
INFO carry-over note saved for 20261209_084430_… (2 messages)
INFO carry-over note added to the first message of 20261209_084430_…
```

**Quick live test:** set `idle_hours: 0.02` (72 seconds), message the agent, wait 2 minutes, message again → the log shows `fresh conversation … reason=idle`. Set it back afterwards.

**Automated tests** (fixed clocks, fake gateway; no Hermes needed):
```bash
python3 tests/test_agent_session_reset.py      # 35 passed
```

---

### Verified live (test agent, Hermes v1.0.0, 2026-12-09, `idle_hours: 0.02`)

| Message | Plugin decision | Reply time |
|---|---|---|
| Test 3, first message after restart | keep (clock started) | ~3 min: the old Sep 8 chat had to be compressed first |
| Test 4, 97 s later, test 3 still being answered | **deferred**: reply running | ~2 min (same old chat) |
| Test 5, after the agent went quiet | **fresh conversation** (`20260908_… → 20261209_…`, reason idle) | seconds |
| Test 6, 17 s later | keep (no double reset) | seconds |

### Verified live: "where we left off" (test agent, v1.1, 2026-12-09, `idle_hours: 0.02`)

| Message | What happened |
|---|---|
| "we are debugging VLAN 30 on switch port 17… just reply OK" | Fresh chat; the previous chat's last 4 messages attached as a note (visible only to the model) → "OK" |
| 95 s later: "where did we leave off?" | Another fresh chat, carrying the note from the one before → **"We left off debugging VLAN 30 on switch port 17."** |
| "use session_search on the earlier chat… quote my exact words" | The agent searched the old chat by the id in the note and quoted the original message word for word |

---

## Uninstall

1. Remove `agent-session-reset` from `plugins.enabled` (or set `agent_session_reset.enabled: false`).
2. `systemctl --user restart hermes-gateway`
3. Optional: `rm -rf ~/.hermes/plugins/agent-session-reset`

Nothing else needs undoing: the plugin only writes one small metadata value per chat (`asr_last_user_msg`), which Hermes ignores, and (v1.1) a small `~/.hermes/agent-session-reset/pending.json` that only exists between a reset and the next reply (safe to delete).

---

## How it works (technical)

See [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## Status

Running daily on five Hermes agents in a home lab. Version history in [CHANGELOG.md](CHANGELOG.md).

Made by Steve Plancher. Released under the [MIT License](LICENSE): free to use, change and share.
