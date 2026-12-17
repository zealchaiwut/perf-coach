"""#2086: per-request memoisation for the Home payload.

``home_payload`` builds many cards that each re-run the same week board, week
view, chronic-load and provider-status reads. While a memo scope is open on a
session, identical calls return the first result instead of re-querying.
Outside a scope (``session.info`` has no memo) the wrapped call is untouched.
"""
from __future__ import annotations

import copy
import functools
from contextlib import contextmanager
from typing import Any, Callable

_KEY = "_request_memo"


@contextmanager
def memo_scope(session):
    session.info[_KEY] = {}
    try:
        yield
    finally:
        session.info.pop(_KEY, None)


def memoized(name: str, *, copy_result: bool = True, skip: Callable[..., bool] | None = None) -> Callable:
    """Memoise on (name, args, kwargs-minus-session) while a scope is open."""
    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            session = kwargs.get("session")
            if session is None:
                for a in args:
                    if hasattr(a, "info") and hasattr(a, "query"):
                        session = a
                        break
            info = getattr(session, "info", None)
            memo = info.get(_KEY) if isinstance(info, dict) else None
            if not isinstance(memo, dict):
                memo = None
            if memo is None or (skip is not None and skip(*args, **kwargs)):
                return fn(*args, **kwargs)
            key = (
                name,
                tuple(repr(a) for a in args if a is not session),
                tuple(sorted((k, repr(v)) for k, v in kwargs.items() if v is not session)),
            )
            if key not in memo:
                memo[key] = fn(*args, **kwargs)
            return copy.deepcopy(memo[key]) if copy_result else memo[key]
        return wrapper
    return deco
