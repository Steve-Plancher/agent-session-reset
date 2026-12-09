# Security policy

This plugin runs inside Hermes agents that hold bot tokens and model credentials, and its
"where we left off" note copies chat text into a new conversation, so security reports are
taken seriously.

## Reporting a vulnerability

Please **don't open a public issue**. Use GitHub's private reporting instead:
**Security tab → Report a vulnerability** on this repository. You'll get a reply as soon as possible,
and a fix will be released before the details are made public.

## What's in scope

- Secrets leaking into the carried-over note (the note is scrubbed with Hermes's redactor,
  and fails closed if the redactor is unavailable).
- A way for someone the agent doesn't accept messages from to reset or read a chat.
- Prompt injection through the carried-over excerpt (it's fenced and labelled as data).
- The `pending.json` handoff file (created `0600` in a `0700` folder).

## Supported versions

Only the latest release gets security fixes.
