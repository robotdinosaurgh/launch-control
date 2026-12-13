"""Per-run secrets: startup token, session cookie value and CSRF value (F6)."""

import secrets, threading, time


from launch_control import state


_token_lock = threading.Lock()


def new_run_secrets():
    """Issue a fresh startup token, session and CSRF value; earlier ones stop working."""
    with _token_lock:
        state.TOKEN, state.SESSION, state.CSRF = (secrets.token_urlsafe(32) for _ in range(3))
        state.TOKEN_ISSUED, state.TOKEN_USED = time.monotonic(), False


def same_secret(given, expected):
    """Constant-time comparison that tolerates missing and non-ASCII input."""
    if not given or not expected:
        return False
    return secrets.compare_digest(str(given).encode("utf-8"), expected.encode("utf-8"))


def redeem_startup_token(candidate):
    with _token_lock:
        if (
            state.TOKEN_USED
            or time.monotonic() - state.TOKEN_ISSUED > state.TOKEN_TTL
            or not same_secret(candidate, state.TOKEN)
        ):
            return False
        state.TOKEN_USED = True
        return True


new_run_secrets()
