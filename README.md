<p align="center">
  <img src="docs/images/social-preview.webp" alt="agent-session-reset: fresh chats every morning. Your agent still knows where you left off." width="100%">
</p>

<h1 align="center">agent-session-reset</h1>

<p align="center">
  <a href="https://github.com/Steve-Plancher/agent-session-reset/actions/workflows/tests.yml"><img src="https://github.com/Steve-Plancher/agent-session-reset/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/Steve-Plancher/agent-session-reset/releases/latest"><img src="https://img.shields.io/github/v/release/Steve-Plancher/agent-session-reset?color=2DD4BF" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/Hermes%20Agent-v1.0%2B-0B1220" alt="Hermes Agent v1.0+">
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB" alt="Python 3.11+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-FFB547" alt="MIT license"></a>
</p>

<p align="center"><b>Fresh chats every morning. Your agent still knows where you left off.</b><br>
A small plugin for <a href="https://github.com/NousResearch/hermes-agent">Hermes Agent</a> that keeps long-running chats fast and focused, without losing your place.</p>

---

Hermes chats never end: every reply re-sends the whole history, so your agent gets **slower**, costs more tokens, and drifts as old topics bleed into new answers. This plugin starts a **fresh chat** on your first message after 4 AM (or after 6 hours of quiet) and hands it a short **"where we left off" note**, so you can say "let's continue" in the morning and your agent knows exactly what you mean.

<p align="center"><img src="docs/images/demo-telegram.webp" alt="A real Telegram exchange: in the evening the user says R3 won't form an OSPF neighbour. The next message starts a fresh chat, and the agent answers 'We left off troubleshooting OSPF' with the details." width="520"></p>
<p align="center"><sub>A real exchange. The second message ran in a brand-new chat; the agent knew the context from the carried-over note. (Idle limit shortened to 72 s for the demo.)</sub></p>

## Quick start

```bash
hermes plugins install Steve-Plancher/agent-session-reset --enable
hermes config edit          # paste the block below, save
hermes gateway restart
```

```yaml
agent_session_reset:
  enabled: true
  at_hour: 4          # first message after 4 AM (local time) starts fresh
  idle_hours: 6       # ...or after 6 hours of quiet
  carry_over:
    enabled: true     # hand the new chat a "where we left off" note
```

That's it. Check `~/.hermes/logs/agent-session-reset.log` for `loaded (pre_gateway_dispatch + pre_llm_call hooks registered)`.

**Requirements:** Hermes Agent v1.0.0+ running as a gateway, with the default `plugins.isolation: in_process`. "4 AM" uses the machine's timezone.

## What it does

When you message your agent, the plugin looks at that chat **before the agent sees your message**:

| Situation | What happens |
|---|---|
| First message after **4 AM** | 🌅 Fresh chat, then your message is answered in it |
| **6 hours** of quiet or more | 🌙 Fresh chat, then your message is answered in it |
| You're mid-conversation | Nothing changes |
| The agent is **still replying** | Waits: never cuts a reply off |
| A slash command (`/status`, `/new`, …) | Ignored: commands aren't conversation |
| A chat-only setting command (`/model … --session`, `/reasoning`, `/fast`, `/yolo`, `/personality`) after a quiet spell | Fresh start **first**, so the setting applies to the new chat and isn't wiped by your next message |
| Someone the agent doesn't accept | Ignored: they can't reset your chats |

A fresh chat is exactly what typing `/new` does. Your agent **keeps** its long-term memory, skills, files and scheduled jobs, and old chats stay searchable; only the running transcript starts over.

### Works with every Hermes agent

<p align="center"><img src="docs/images/compatibility.webp" alt="Works with every Hermes agent: any role, any chat app, any model. Requires Hermes Agent v1.0+." width="85%"></p>

It hooks into the Hermes gateway before any app-specific code runs, so it doesn't care what your agent does, which model it uses, or which chat app you use. **Tested live on Telegram and Discord.**

### Where we left off

<p align="center"><img src="docs/images/how-it-works.webp" alt="How it works: 1. you go quiet (after 4 AM or 6 h idle); 2. fresh chat plus a note (last few messages, secrets scrubbed); 3. pick up where you left off (it can search the old chat for details)." width="85%"></p>

1. **Just before the reset**, the plugin reads the old chat's last few messages (default 6, at most 2,500 characters). Tool output and images are skipped, and secrets are scrubbed with Hermes's own redactor.
2. Your **first message in the new chat** carries that note once, fenced and labelled as quoted data, not instructions. Only the model sees it; your chat looks normal.
3. The note includes the **old chat's id**, so the agent can look up exact details with Hermes's `session_search` tool instead of guessing. You can also `/resume` the old chat.
4. Chats that ended more than **24 hours** ago get no note, so a week-old topic never pops up uninvited.

No extra AI call: just ~2,500 characters more on the first reply of the day.

## Why reset?

<p align="center"><img src="docs/images/why-reset.webp" alt="Why reset? Never-reset chat: about 7 s per step, 223 messages of history re-sent every reply. Fresh chat: about 3 s per step." width="85%"></p>

Measured on a real Hermes v1.0 agent (December 2026): a chat left running for five days had grown to 223 messages (~212,000 characters). Each model step took **~7 s**; in a fresh chat, **~3 s**, with first words on screen in ~1.5 s.

### Design

- **Uses Hermes's own `/new` path.** Everything a normal `/new` cleans up is cleaned up the same way. Nothing is reimplemented.
- **No timers, no background work.** It only acts when *you* send a message. An idle agent does nothing.
- **Can't be fooled by background activity.** It keeps its own "last real message from you" clock, so scheduled jobs and internal turns never keep a chat alive or trigger a reset.
- **Fails safe.** Unknown sender: no change. Reply running: waits. Any error: logged, and your message goes through on the existing chat. It never blocks or drops a message.
- **Small and auditable.** About 400 lines of Python, no dependencies beyond Hermes, 38 tests, and it passes `hermes plugins validate` with no warnings.

## Settings

All under `agent_session_reset:` in `config.yaml`. Changes apply on the next message; no restart needed.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Master switch. |
| `at_hour` | — | Daily boundary, local hour 0–23. Leave out to disable. |
| `idle_hours` | — | Quiet time before a reset (decimals OK, e.g. `0.5`). Leave out to disable. |
| `carry_over.enabled` | `false` | The "where we left off" note. |
| `carry_over.messages` | `6` | How many of the old chat's last messages to carry (1–20). |
| `carry_over.max_chars` | `2500` | Size cap for the note (300–8000). Oldest lines are dropped first. |
| `carry_over.max_age_hours` | `24` | Older chats get no note. |

Invalid values are ignored (that rule is skipped); they never crash anything.

## Check it works

Every decision is logged, one line per message, in `~/.hermes/logs/agent-session-reset.log`:

```
INFO keep: agent:main:telegram:dm:123… last user message 2026-12-09 03:38:19, within limits
INFO fresh conversation for agent:main:telegram:dm:123… (reason=idle, 20261208_… -> 20261209_…)
INFO carry-over note saved for 20261209_… (2 messages)
INFO carry-over note added to the first message of 20261209_…
```

**Try it in two minutes:** set `idle_hours: 0.02` (72 seconds), message your agent, wait two minutes, ask "where did we leave off?", then set it back. Live test results are in [docs/VERIFICATION.md](docs/VERIFICATION.md).

## Update and uninstall

```bash
hermes plugins update agent-session-reset      # update
hermes plugins remove agent-session-reset      # uninstall
hermes gateway restart
```

Nothing else needs undoing: the plugin only stores one small timestamp per chat (which Hermes ignores) and a tiny `~/.hermes/agent-session-reset/pending.json` that exists only between a reset and the next reply.

## More

- [How it works](docs/HOW-IT-WORKS.md): the hooks, decision steps and failure modes
- [Verification](docs/VERIFICATION.md): live test results on Telegram and Discord
- [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## License

[MIT](LICENSE) © 2026 Steve Plancher. Not affiliated with Nous Research or the Hermes Agent project.
