"""What the desk says happened to an option (a barrier touched, settlement/knock.py; a swaption exercised,
settlement/exercise.py), as kept in the trade's terms: who may write it, and what was said before.

Each has one writer, its own route, which checks it and stamps who and when. A booking or an edit of the terms carries
the whole block, so without `kept` it could write a record nobody checked, or lose one. And each statement is added to a
log beside the record: a change of mind moves the trade's value, so what it replaced must be readable. The log is in the
terms because the events table takes a fixed list of types."""
from __future__ import annotations

from typing import Optional

KEYS = ("knocked", "knock_date", "knock_level", "knock_recorded", "knock_log", "exercise", "exercise_log")


def kept(new: Optional[dict], was: Optional[dict] = None) -> dict:
    """The terms a client sent with the desk's records as the trade already holds them (none, on a booking)."""
    return {**{k: v for k, v in (new or {}).items() if k not in KEYS}, **{k: v for k, v in (was or {}).items() if k in KEYS}}


def logged(terms: dict, key: str, said: dict) -> dict:
    """The terms with one more statement at the end of the log `key`. Nothing already in it is changed."""
    return {**terms, key: [*(terms.get(key) or []), said]}
