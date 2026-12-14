"""Stop password guessing: after 5 wrong passwords, a username is locked.

The count is kept in the running app's memory, shared by all visitors (a new
browser tab does not reset it). Restarting the app clears it.
"""
import math
import threading
import time

MAX_TRIES = 5
LOCK_SECONDS = 5 * 60

_failures = {}               # username -> (wrong tries, time of the last one)
_lock = threading.Lock()


def minutes_locked(username, now=None):
    """Minutes left until this username may try again (0 = not locked)."""
    now = time.time() if now is None else now
    with _lock:
        count, last = _failures.get(username, (0, 0))
        if now - last >= LOCK_SECONDS:       # old mistakes are forgotten
            _failures.pop(username, None)
            return 0
        if count < MAX_TRIES:
            return 0
        return math.ceil((LOCK_SECONDS - (now - last)) / 60)


def record_try(username, correct, now=None):
    """Count a wrong password; a correct one clears the count."""
    now = time.time() if now is None else now
    with _lock:
        if correct:
            _failures.pop(username, None)
        else:
            count, last = _failures.get(username, (0, 0))
            if now - last >= LOCK_SECONDS:
                count = 0
            _failures[username] = (count + 1, now)


def guard(check_password, on_locked):
    """Wrap a check_password(username, password) function with the limit.

    While a username is locked the password is not even checked (so the right
    one does not work either). on_locked(minutes) is called to tell the page.
    """
    def guarded(username, password):
        minutes = minutes_locked(username)
        if minutes:
            on_locked(minutes)
            return False
        correct = check_password(username, password)
        record_try(username, correct)
        if not correct and minutes_locked(username):
            on_locked(minutes_locked(username))
        return correct

    return guarded
