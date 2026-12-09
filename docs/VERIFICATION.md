# Verification

Live tests on a real Hermes Agent v1.0.0 gateway, December 2026. For each test the idle
limit was shortened to `idle_hours: 0.02` (72 seconds) and set back afterwards. Every row
below was checked against the plugin's log and the agent's session database.

## Fresh chats (v1.0)

Telegram.

| Message | Plugin decision | Reply time |
|---|---|---|
| First message after restart | keep (clock started) | ~3 min: the old, months-long chat had to be compressed first |
| 97 s later, while the first was still being answered | **deferred**: reply running | ~2 min (same old chat) |
| After the agent went quiet | **fresh conversation** (reason `idle`) | seconds |
| 17 s later | keep (no double reset) | seconds |

## "Where we left off" note (v1.1)

Telegram.

| Message | What happened |
|---|---|
| "we are debugging VLAN 30 on switch port 17… just reply OK" | Fresh chat; the previous chat's last 4 messages attached as a note (visible only to the model) → "OK" |
| 95 s later: "where did we leave off?" | Another fresh chat, carrying the note → **"We left off debugging VLAN 30 on switch port 17."** |
| "use session_search on the earlier chat… quote my exact words" | The agent searched the old chat by the id in the note and quoted the original message word for word |

The stored transcript shows the note only in the message sent to the model (`api_content`);
the chat display keeps exactly what the user typed.

## Demo exchange (v1.1.2)

Telegram, shown in the README.

| Message | What happened |
|---|---|
| "Stopping for tonight. Where I'm at: R1 and R2 are OSPF neighbours in area 0, but R3 won't come up…" | One-line acknowledgement |
| "Morning! Where did we leave off?" (new chat) | **"We left off troubleshooting OSPF: R1 and R2 are neighbours in area 0. R3 still won't form a neighbour relationship. You suspected a hello-timer mismatch, but hadn't confirmed it."** |

## Discord (v1.1.2)

| Message | What happened |
|---|---|
| "the test value is 42. Just reply OK." (first message in the channel) | `skip: no conversation yet` → "OK" |
| 80 s later: "What was the test value? One line." | **fresh conversation** for the Discord channel session, note added → **"The test value was 42."** |

## Plugin validation

`hermes plugins validate` (Hermes v1.0.0): all checks pass, no warnings (manifest, hooks,
security scan, no core overrides, no private core imports, `requires_hermes: ">=1.0.0"`).
`hermes plugins install Steve-Plancher/agent-session-reset --enable` installs and enables it
from GitHub in one step.
