# How agent-session-reset works

## The hook

Hermes gateways run plugin hooks named `pre_gateway_dispatch` **once per inbound message, before authorization and before the agent runs**. The hook receives the message `event`, the `gateway` and its `session_store`. It may rewrite or drop the message; this plugin never does either. It always returns `None`, so normal dispatch continues.

## Decision steps (per message)

1. **Skip** slash commands (`event.get_command()`): `/status`, `/new` and so on are bookkeeping, not conversation.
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

## Tests

`tests/test_agent_session_reset.py`: 15 tests covering boundary math (idle, daily, before/after `at_hour`, aware vs naive timestamps, bad values), and hook behaviour against a fake gateway/store: keep vs reset, text stripped, no double reset, slash commands ignored, unauthorized ignored, running reply deferred, policy off, errors swallowed, and reading settings from a file.
