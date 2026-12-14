"""Tests for the wrong-password lock (no web app needed).

Run:  python test_login.py
"""
from utils import login_limit as limit


def test_locks_after_five_wrong_tries():
    for n in range(limit.MAX_TRIES):
        assert limit.minutes_locked("a", now=1000 + n) == 0
        limit.record_try("a", False, now=1000 + n)
    assert limit.minutes_locked("a", now=1010) == 5
    assert limit.minutes_locked("b", now=1010) == 0       # others are not locked


def test_lock_ends():
    for _ in range(limit.MAX_TRIES):
        limit.record_try("c", False, now=2000)
    assert limit.minutes_locked("c", now=2000 + limit.LOCK_SECONDS) == 0


def test_correct_password_clears_the_count():
    for _ in range(limit.MAX_TRIES - 1):
        limit.record_try("d", False, now=3000)
    limit.record_try("d", True, now=3000)
    limit.record_try("d", False, now=3000)
    assert limit.minutes_locked("d", now=3000) == 0


def test_right_password_is_refused_while_locked():
    told = []
    check = limit.guard(lambda user, password: password == "right", told.append)
    for _ in range(limit.MAX_TRIES):
        assert check("e", "wrong") is False
    assert check("e", "right") is False
    assert told == [5, 5]      # on the 5th wrong try, and on the refused right one


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("All checks passed.")
