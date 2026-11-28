"""In-memory lifecycle of conversation requests, scoped to each asyncio task."""
from contextvars import ContextVar
import json
import os
import time
import uuid

from backtalk.desktop_session import event

_turn = ContextVar("desktop_activity", default=None)
_rows = {}


def publish():
    event("activity", json.dumps(list(_rows.values()), ensure_ascii=False))


def start(text):
    if os.environ.get("BDALAK_DESKTOP") != "1":
        return None
    key = uuid.uuid4().hex
    token = _turn.set(key)
    _rows[key] = dict(id=key, label=" ".join(text.split())[:120], started=time.time(),
                      phase="עיבוד מקומי", active=True, ended=None)
    for old in [k for k,r in _rows.items() if not r["active"]][:-8]:
        del _rows[old]
    publish()
    return token


def phase(label):
    row = _rows.get(_turn.get())
    if row and row["active"]:
        row["phase"] = label
        publish()


def finish(token, label):
    if token is None:
        return
    row = _rows[_turn.get()]
    if label=="הוחזרה תשובה" and row["phase"].startswith("נדחתה · "):
        label=row["phase"]
    row.update(phase=label, active=False, ended=time.time())
    _turn.reset(token)
    publish()
