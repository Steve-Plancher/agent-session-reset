# How agent-session-reset works

## The hook

Hermes gateways run plugin hooks named `pre_gateway_dispatch` **once per inbound message, before authorization and before the agent runs**. The hook receives the message `event`, the `gateway` and its `session_store`. It may rewrite or drop the message; this plugin never does either. It always returns `None`, so normal dispatch continues.

## Decision steps (per message)

1. **Skip** slash commands (`event.get_command()`): `/status`, `/new` and so on are bookkeeping, not conversation. Exception (v1.1.3): chat-only setting commands (`/model`, `/reasoning`, `/fast`, `/yolo`, `/personality`) are checked like a message, because Hermes keeps those settings per chat and a later fresh start would wipe them; they never move the activity clock.
2. **Authorize** with the gateway's own helper `_is_user_authorized_for_source(source)`. Anything unclear (exception, awaitable, missing helper) counts as **not authorized**: no reset, no clock write. This matters because an outsider's message can map to a shared chat route.
3. **Read settings** with Hermes's own `hermes_cli.config.load_config_readonly()`. The gateway's interpreter has no bare `yaml` module, so plain YAML is only used by the offline tests.
4. **Find the chat**: `gateway._session_key_for_source(source)` → `session_store.lookup_by_session_key(key)`. No chat yet means it's new anyway, so nothing to do.
5. **Last real user message** = metadata `asr_last_user_msg` (our own clock). For chats that predate the plugin, fall back once to the entry's `updated_at`/`created_at`.
   - Why not always `updated_at`? Hermes stamps it on *every* turn, including internal and background turns and restarts, so it would never look idle.
6. **Boundaries** (local time):
   - `idle`: `now - last >= idle_hours`
   - `daily`: `last` is before today's `at_hour` boundary (or yesterday's, if it's earlier than `at_hour` now)
7. **Within limits** → write `asr_last_user_msg = now` via `set_session_metadata` (which deliberately doesn't touch `updated_at`). Done.
8. **Past a boundary**:
   - If `gateway._is_session_running(key)`, **defer**: no reset, clock not moved, so the next message re-checks.
   - Else call the gateway's real `/new` handler `gateway._handle_reset_command(event_copy)`, where `event_copy = dataclasses.replace(event, text="")`. With the text left in, `/new` would treat your message as the new chat's *title*.
   - Confirm the session id changed, stamp the clock (so the next message doesn't reset again), and log it.
9. The original event (with your text) continues to dispatch into the **new** session.

## The "where we left off" note (v1.1)

Two hooks share one small file, `~/.hermes/agent-session-reset/pending.json` (folder `0700`, file created `0600` before any content is written, swapped in atomically):

1. **In `pre_gateway_dispatch`, just before calling `/new`** (only when `carry_over.enabled` is true and the last user message is within `max_age_hours`):
   - `session_store.load_transcript(old_session_id)` reads the old chat (it follows compression continuations).
   - `build_excerpt` keeps the last `messages` **user/assistant text** turns, oldest first. Tool rows, tool-call-only replies and image parts are skipped, whitespace is collapsed, each line is clipped to a third of `max_chars`, and the oldest lines are dropped until the total fits.
   - Every line goes through Hermes's public plugin redactor, `ctx.redact_text(text, force=True)` (forced on, because the note goes to the model provider). If it raises, that line is **dropped**; if no redactor is available inside Hermes, **no note is made** (fails closed). Only outside Hermes (offline tests) is a small regex fallback used.
   - Any earlier note (at the `[Earlier conversation — for reference]` marker) and any `previous_chat_excerpt` tag is cut out of every line, user or agent, so notes never nest and quoted text can't break out of the fence.
   - After `/new` confirms a new session id, the note is saved under that **new** id.
2. **In `pre_llm_call`** (runs before every model call): if the file doesn't exist, return at once (the normal case). Otherwise pop the note for this `session_id` and return `{"context": note}`. Hermes appends hook context to the **current user message at API time only**; the chat display keeps your exact text. Hermes then replays those same bytes on later turns (prompt-cache stability), so the note stays in that chat's history without being re-injected.
3. Notes older than 48 hours are pruned; the file is deleted when empty.

The note tells the model: when the old chat ended; its last messages, inside a `<previous_chat_excerpt>` fence labelled as data only, not instructions; to use them only if you pick that work back up, and to `session_search` the old session id for exact details (or that you can `/resume` it). Hermes caps hook context at 10,000 characters; the note's maximum (8,000 + framing) stays under it.

## What `/new` cleans up (done by Hermes, not by us)

Stops the chat's turn slot, bumps the run generation, evicts the cached agent, clears conversation-scoped state (per-chat model/reasoning overrides, security state), interrupts background delegations tied to the old chat, rotates the durable session (route + transcript end + state DB row), fires the `session:end`/`session:reset` gateway hooks and the `on_session_finalize`/`on_session_reset` plugin hooks, and rebinds Telegram topic lanes.

## Logging

Logger `agent_session_reset` writes to `~/.hermes/logs/agent-session-reset.log` (rotating, 256 KB × 2): `loaded`, `keep`, `skip: …`, `fresh conversation …`, `deferring`, and warnings.

## Failure modes

| Problem | Result |
|---|---|
| Settings missing/invalid | Plugin does nothing (logged) |
| Gateway internals renamed in a future Hermes | Logged warning, no reset; messages unaffected |
| `/new` handler raises | Logged; message continues on the existing chat |
| Reply in flight at the boundary | Reset deferred to the next message |
| Old chat can't be read (v1.1) | Reset still happens, without a note (logged) |
| Note can't be saved or injected (v1.1) | Logged; the message goes on without it |

## Tests

`tests/test_agent_session_reset.py`: 42 tests. The first 15 cover boundary math (idle, daily, before/after `at_hour`, aware vs naive timestamps, bad values), and hook behaviour against a fake gateway/store: keep vs reset, text stripped, no double reset, slash commands ignored, unauthorized ignored, running reply deferred, policy off, errors swallowed, and reading settings from a file. The v1.1 tests cover carry-over settings (off by default, bad values clamped), the excerpt (text turns only, char budget, secret scrubbing, no nested notes), the note text (session pointer, `/resume`, time), the pending file (delivered once, only to the new chat, stale notes pruned, no file created on a miss), and the reset flow (note saved for the new chat; none when the old chat is too old, when carry-over is off, or when the transcript can't be read, while the reset still happens), plus both hooks registering. The v1.1.1 tests cover the data fence (and that quoted text can't close it), stripping old notes from agent lines, the private file/folder modes, and failing closed inside Hermes without its redactor. The v1.1.2 tests cover the public redaction API (used when registered, a broken redactor drops the line) and that the plugin imports no private Hermes modules. The v1.1.3 tests cover chat-only setting commands after a quiet spell (fresh start first, no second reset on the next message, `@bot` suffixes), that they change nothing within the window, and that other commands still never reset.

## Requirements

- Hermes Agent v1.0.0+ running as a gateway (`requires_hermes: ">=1.0.0"` in `plugin.yaml`).
- `plugins.isolation: in_process` (the default). Under `host` isolation the gateway and session store handed to `pre_gateway_dispatch` are placeholders, so the plugin logs `skip: hook payload incomplete` and does nothing.
