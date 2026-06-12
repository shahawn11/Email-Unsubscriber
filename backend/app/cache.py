"""Per-account scan cache.

In-memory + TTL: avoids re-hitting Gmail on every /api/subscriptions call and on
the lookup that /api/unsubscribe performs. Single-process only — for multi-worker
or multi-host SaaS, swap this module's get/set/invalidate for Redis (same API).
"""
import time
from threading import Lock

TTL = 600  # seconds a cached scan stays fresh
_store: dict = {}  # account_id -> (timestamp, data)
_lock = Lock()


def get(key):
    with _lock:
        entry = _store.get(key)
        if not entry:
            return None
        ts, data = entry
        if time.time() - ts > TTL:
            _store.pop(key, None)
            return None
        return data


def age(key):
    with _lock:
        entry = _store.get(key)
        return None if not entry else time.time() - entry[0]


def set(key, data):  # noqa: A001 - small module, clear name
    with _lock:
        _store[key] = (time.time(), data)


def invalidate(key):
    with _lock:
        _store.pop(key, None)
