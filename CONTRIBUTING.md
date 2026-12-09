# Contributing

Thanks for your interest! Bug reports, ideas and pull requests are all welcome.

## Reporting a bug

Open an issue with the **Bug report** template. The most useful things to include:

- your Hermes Agent version (`hermes --version`) and plugin version (`plugin.yaml`);
- the chat app (Telegram, Discord, …);
- the relevant lines from `~/.hermes/logs/agent-session-reset.log` (remove anything private).

## Making a change

1. Fork the repo and create a branch.
2. Write a test first in `tests/test_agent_session_reset.py`. The tests use a fake gateway and
   fixed clocks, so no Hermes install is needed.
3. Make the change. Keep it small: the plugin must never block or drop a message, so new code
   paths should fail safe (log and continue).
4. Run the checks:
   ```bash
   pip install pytest pyyaml ruff
   ruff check .
   python -m pytest -q tests/
   ```
5. If you can, try it on a real Hermes gateway (`idle_hours: 0.02` makes a reset happen after
   72 seconds) and mention what you saw in the pull request.
6. Add a line to `CHANGELOG.md`.

## Ground rules

- Use Hermes's public plugin APIs (`ctx.*`); `hermes plugins validate` should pass with no warnings.
- No new runtime dependencies.
- Be kind: see the [Code of Conduct](CODE_OF_CONDUCT.md).
