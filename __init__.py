"""agent-session-reset: start a fresh conversation after a quiet spell or once a day.

A small Hermes plugin (2026-12-09). Hermes v1.0.0 core ignores the old
``session_reset`` setting, so long chats never end and every reply re-sends the whole
history. This plugin brings a nightly / idle fresh start back, without third-party code.

How it works (lazily, on your next message; no timers, no background writes):
1. On every inbound gateway message (``pre_gateway_dispatch``) it skips slash commands and
   senders the gateway would reject (asks the gateway's own authorization helper).
2. It reads ``agent_session_reset`` from config.yaml::

       agent_session_reset:
         enabled: true
         at_hour: 4        # local hour: first message after 4 AM starts fresh
         idle_hours: 6     # or: first message after 6 h of quiet starts fresh

3. It compares the chat's own user-activity clock (session metadata ``asr_last_user_msg``,
   moved only by real user messages that reach this hook; NOT ``updated_at``, which every
   internal turn stamps) against those boundaries.
4. Past a boundary, and only if no reply is running for that chat, it resets through the
   gateway's own ``/new`` handler (same cleanup as typing /new), with the message text
   stripped so the new chat isn't titled after your message. Then your message goes on as
   normal into the fresh conversation. Long-term memory, notes and skills are untouched.

Any error -> log and continue on the existing conversation. It never blocks a message.
"""
from __future__ import annotations

import dataclasses
import inspect
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("agent_session_reset")


def _setup_file_log() -> None:
    """Own small log (~/.hermes/logs/agent-session-reset.log, 256 KB x 2): one line per decision."""
    if any(getattr(h, "_asr", False) for h in logger.handlers):
        return
    try:
        from logging.handlers import RotatingFileHandler
        path = _hermes_home() / "logs" / "agent-session-reset.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(path, maxBytes=256_000, backupCount=1)
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        h._asr = True
        logger.addHandler(h)
        logger.setLevel(logging.INFO)
    except Exception:
        pass

META_KEY = "asr_last_user_msg"
CONFIG_KEY = "agent_session_reset"
_cache: dict[str, Any] = {"mtime": None, "data": None}


def _hermes_home() -> Path:
    return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")


def _load_config(path: Optional[Path]) -> dict:
    """Hermes's own config loader (works inside the gateway, which has no bare ``yaml``);
    plain YAML only for an explicit *path* (tests) or when Hermes isn't importable."""
    if path is None:
        try:
            from hermes_cli.config import load_config_readonly
            return load_config_readonly() or {}
        except ImportError:
            path = _hermes_home() / "config.yaml"
    mtime = path.stat().st_mtime
    if _cache["mtime"] != mtime:
        import yaml
        _cache["data"], _cache["mtime"] = yaml.safe_load(path.read_text()) or {}, mtime
    return _cache["data"]


def read_policy(path: Optional[Path] = None) -> Optional[dict]:
    """The ``agent_session_reset`` block; None when off or unreadable (logged once per cause)."""
    try:
        policy = _load_config(path).get(CONFIG_KEY)
    except Exception as exc:
        logger.warning("could not read settings: %s", exc)
        return None
    if not isinstance(policy, dict) or not policy.get("enabled", False):
        return None
    return policy


def _local_naive(value: Any) -> Optional[datetime]:
    """datetime/ISO string -> naive local time (so naive and aware stamps compare safely)."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    return value.astimezone().replace(tzinfo=None) if value.tzinfo else value


def last_user_activity(entry: Any) -> Optional[datetime]:
    """Our clock first; ``updated_at``/``created_at`` only once, for chats that predate us."""
    meta = getattr(entry, "metadata", None) or {}
    stamp = _local_naive(meta.get(META_KEY)) if isinstance(meta, dict) else None
    if stamp is not None:
        return stamp
    return _local_naive(getattr(entry, "updated_at", None) or getattr(entry, "created_at", None))


def reset_reason(policy: dict, last: Optional[datetime], now: datetime) -> Optional[str]:
    """'idle' / 'daily' when *last* user activity is past a boundary, else None. Never raises."""
    try:
        if last is None:
            return None
        idle_h = policy.get("idle_hours")
        if isinstance(idle_h, (int, float)) and not isinstance(idle_h, bool) and idle_h > 0:
            if now - last >= timedelta(hours=float(idle_h)):
                return "idle"
        at_hour = policy.get("at_hour")
        if isinstance(at_hour, int) and not isinstance(at_hour, bool) and 0 <= at_hour <= 23:
            boundary = now.replace(hour=at_hour, minute=0, second=0, microsecond=0)
            if boundary > now:
                boundary -= timedelta(days=1)
            if last < boundary:
                return "daily"
    except Exception:
        logger.debug("agent-session-reset: boundary check failed", exc_info=True)
    return None


def _is_command(event: Any) -> bool:
    get_command = getattr(event, "get_command", None)
    if callable(get_command):
        try:
            return bool(get_command())
        except Exception:
            pass
    text = getattr(event, "text", None)
    return isinstance(text, str) and text.lstrip().startswith("/")


def _authorized(gateway: Any, source: Any) -> bool:
    """The gateway's own verdict; anything unclear counts as NOT authorized (fail closed)."""
    for name in ("_is_user_authorized_for_source", "_is_user_authorized"):
        helper = getattr(gateway, name, None)
        if callable(helper):
            try:
                verdict = helper(source)
            except Exception:
                return False
            if inspect.isawaitable(verdict):
                close = getattr(verdict, "close", None)
                if callable(close):
                    close()
                return False
            return bool(verdict)
    return False


def _stamp(store: Any, key: str, now: datetime) -> None:
    try:
        store.set_session_metadata(key, META_KEY, now.isoformat())
    except Exception:
        logger.debug("agent-session-reset: clock stamp failed", exc_info=True)


async def maybe_reset(event: Any, gateway: Any = None, session_store: Any = None,
                      _now: Optional[datetime] = None, **_extra: Any) -> None:
    """pre_gateway_dispatch hook. Always returns None (= normal dispatch)."""
    try:
        source = getattr(event, "source", None)
        if session_store is None or gateway is None or source is None:
            logger.info("skip: hook payload incomplete (store=%s gateway=%s source=%s)",
                        session_store is not None, gateway is not None, source is not None)
            return None
        if _is_command(event):
            return None  # slash commands never count as conversation
        if not _authorized(gateway, source):
            logger.info("skip: sender not authorized")
            return None
        policy = read_policy()
        if not policy:
            logger.info("skip: agent_session_reset off or unreadable in config.yaml")
            return None
        key_fn = getattr(gateway, "_session_key_for_source", None)
        key = key_fn(source) if callable(key_fn) else None
        entry = session_store.lookup_by_session_key(key) if key else None
        if entry is None:
            logger.info("skip: no conversation yet for %s", key)
            return None  # no conversation yet: it starts fresh anyway
        now = _now or datetime.now()
        last = last_user_activity(entry)
        reason = reset_reason(policy, last, now)
        if reason is None:
            logger.info("keep: %s last user message %s, within limits", key, last)
            _stamp(session_store, key, now)
            return None
        running = getattr(gateway, "_is_session_running", None)
        if callable(running) and running(key):
            logger.info("agent-session-reset: %s past %s boundary but a reply is running; deferring", key, reason)
            return None  # clock not moved: the next message re-checks
        funnel = getattr(gateway, "_handle_reset_command", None)
        if not callable(funnel):
            logger.warning("agent-session-reset: gateway has no /new handler; skipping reset")
            return None
        old_sid = getattr(entry, "session_id", None)
        try:
            quiet_event = dataclasses.replace(event, text="")  # no /new title from your message
        except Exception:
            logger.warning("agent-session-reset: could not copy the event; skipping reset")
            return None
        outcome = funnel(quiet_event)
        if inspect.isawaitable(outcome):
            await outcome
        new_entry = session_store.lookup_by_session_key(key)
        new_sid = getattr(new_entry, "session_id", None)
        if new_sid and new_sid != old_sid:
            _stamp(session_store, key, now)
            logger.info("agent-session-reset: fresh conversation for %s (reason=%s, %s -> %s)",
                        key, reason, old_sid, new_sid)
        else:
            logger.warning("agent-session-reset: /new handler ran but session id did not change for %s", key)
    except Exception:
        logger.warning("agent-session-reset: failed; continuing on the existing conversation", exc_info=True)
    return None


def register(ctx: Any) -> None:
    _setup_file_log()
    logger.info("loaded (pre_gateway_dispatch hook registered)")
    ctx.register_hook("pre_gateway_dispatch", maybe_reset)
