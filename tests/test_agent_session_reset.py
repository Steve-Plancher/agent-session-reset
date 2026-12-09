"""Tests for agent-session-reset. Fixed clocks, fake gateway/store; no Hermes needed.

Run:  python3 -m pytest tests/   (or)   python3 tests/test_agent_session_reset.py
"""
import asyncio
import dataclasses
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import importlib.util

_spec = importlib.util.spec_from_file_location("asr", Path(__file__).resolve().parents[1] / "__init__.py")
asr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(asr)

POLICY = {"enabled": True, "at_hour": 4, "idle_hours": 6}
NOW = datetime(2026, 12, 9, 9, 30)  # 9:30 AM


@dataclasses.dataclass
class Event:
    text: str
    source: object = "telegram:user"

    def get_command(self):
        t = self.text.lstrip()
        return t[1:].split()[0] if t.startswith("/") and len(t) > 1 else None


class Store:
    def __init__(self, entry):
        self.entry = entry
        self.meta_writes = []

    def lookup_by_session_key(self, key):
        return self.entry

    def set_session_metadata(self, key, k, v):
        self.entry.metadata[k] = v
        self.meta_writes.append(v)
        return True


class Gateway:
    def __init__(self, store, authorized=True, running=False):
        self.store, self.authorized, self.running = store, authorized, running
        self.reset_events = []

    def _is_user_authorized_for_source(self, source):
        return self.authorized

    def _session_key_for_source(self, source):
        return "agent:main:telegram:dm:1"

    def _is_session_running(self, key):
        return self.running

    async def _handle_reset_command(self, event):
        self.reset_events.append(event)
        self.store.entry = SimpleNamespace(session_id=self.store.entry.session_id + "-new",
                                           metadata=dict(self.store.entry.metadata),
                                           updated_at=NOW, created_at=NOW)


def entry(last=None, updated=None):
    meta = {asr.META_KEY: last.isoformat()} if last else {}
    return SimpleNamespace(session_id="s1", metadata=meta, updated_at=updated or NOW, created_at=NOW)


def run(event, gw, store, now=NOW):
    asr.read_policy = lambda path=None: POLICY  # no config file needed
    asyncio.run(asr.maybe_reset(event, gateway=gw, session_store=store, _now=now))


# ---- pure boundary logic -------------------------------------------------
def test_within_window_no_reset():
    assert asr.reset_reason(POLICY, NOW - timedelta(minutes=30), NOW) is None


def test_idle_six_hours_resets():
    assert asr.reset_reason({"idle_hours": 6}, NOW - timedelta(hours=6, minutes=1), NOW) == "idle"


def test_daily_boundary_resets_first_message_after_4am():
    last = datetime(2026, 12, 9, 2, 0)  # 2 AM, now 9:30 AM, 7.5 h quiet (> idle too)
    assert asr.reset_reason({"at_hour": 4}, last, NOW) == "daily"


def test_daily_before_4am_uses_yesterdays_boundary():
    now = datetime(2026, 12, 9, 3, 0)
    assert asr.reset_reason({"at_hour": 4}, datetime(2026, 12, 8, 23, 0), now) is None
    assert asr.reset_reason({"at_hour": 4}, datetime(2026, 12, 8, 3, 59), now) == "daily"


def test_aware_timestamps_compare_safely():
    last = datetime(2026, 12, 9, 14, 0, tzinfo=timezone.utc)  # aware
    assert asr.last_user_activity(entry(updated=last)) is not None


def test_bad_values_fail_open():
    assert asr.reset_reason({"at_hour": "4", "idle_hours": True}, NOW - timedelta(days=3), NOW) is None


# ---- hook behaviour --------------------------------------------------------
def test_recent_message_just_stamps_clock():
    store = Store(entry(last=NOW - timedelta(minutes=20)))
    gw = Gateway(store)
    run(Event("hey"), gw, store)
    assert gw.reset_events == [] and store.meta_writes == [NOW.isoformat()]


def test_idle_message_resets_with_text_stripped_and_restamps():
    store = Store(entry(last=NOW - timedelta(hours=7)))
    gw = Gateway(store)
    run(Event("good morning, what's on today?"), gw, store)
    assert len(gw.reset_events) == 1
    assert gw.reset_events[0].text == ""  # new chat is NOT titled after the message
    assert store.entry.session_id == "s1-new"
    assert store.entry.metadata[asr.META_KEY] == NOW.isoformat()  # no double reset next message


def test_second_message_after_reset_does_not_reset_again():
    store = Store(entry(last=NOW - timedelta(hours=7)))
    gw = Gateway(store)
    run(Event("one"), gw, store)
    run(Event("two"), gw, store, now=NOW + timedelta(seconds=20))
    assert len(gw.reset_events) == 1


def test_slash_commands_are_ignored():
    store = Store(entry(last=NOW - timedelta(hours=7)))
    gw = Gateway(store)
    run(Event("/status"), gw, store)
    assert gw.reset_events == [] and store.meta_writes == []


def test_unauthorized_sender_changes_nothing():
    store = Store(entry(last=NOW - timedelta(hours=7)))
    gw = Gateway(store, authorized=False)
    run(Event("hi"), gw, store)
    assert gw.reset_events == [] and store.meta_writes == []


def test_running_reply_defers_reset_and_keeps_clock():
    store = Store(entry(last=NOW - timedelta(hours=7)))
    gw = Gateway(store, running=True)
    run(Event("hi"), gw, store)
    assert gw.reset_events == [] and store.meta_writes == []


def test_policy_off_does_nothing():
    store = Store(entry(last=NOW - timedelta(hours=7)))
    gw = Gateway(store)
    asr.read_policy = lambda path=None: None
    asyncio.run(asr.maybe_reset(Event("hi"), gateway=gw, session_store=store, _now=NOW))
    assert gw.reset_events == [] and store.meta_writes == []


def test_errors_never_block_the_message():
    class Boom(Gateway):
        async def _handle_reset_command(self, event):
            raise RuntimeError("boom")
    store = Store(entry(last=NOW - timedelta(hours=7)))
    run(Event("hi"), Boom(store), store)  # must not raise


def test_read_policy_from_config(tmp_path=None):
    import tempfile
    d = Path(tempfile.mkdtemp())
    (d / "config.yaml").write_text("agent_session_reset:\n  enabled: true\n  at_hour: 4\n  idle_hours: 6\n")
    asr._cache.update(mtime=None, data=None)
    real = _spec.loader  # re-load module to get the unpatched read_policy
    fresh = importlib.util.module_from_spec(_spec)
    real.exec_module(fresh)
    assert fresh.read_policy(d / "config.yaml") == {"enabled": True, "at_hour": 4, "idle_hours": 6}
    (d / "config.yaml").write_text("agent_session_reset:\n  enabled: false\n")
    import os, time
    os.utime(d / "config.yaml", (time.time() + 5, time.time() + 5))
    assert fresh.read_policy(d / "config.yaml") is None


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok ", t.__name__)
    print(f"{len(tests)} passed")
