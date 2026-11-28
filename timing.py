"""Interruptible post-response delay, shared by future agent adapters."""
from time import monotonic
import math

POST_RESPONSE_DELAY = 300
POLL_INTERVAL = 30

def wait_before_check(cancel, seconds, report, clock=monotonic):
    """Wait without querying GitHub. Return False on cancellation."""
    deadline = clock() + seconds
    while not cancel.is_set():
        remaining = deadline - clock()
        if remaining <= 0:
            return not cancel.is_set()
        report(math.ceil(remaining))
        if cancel.wait(min(remaining, POLL_INTERVAL)):
            return False
    return False

def response_delay(tag):
    """Only explicit nonterminal markers are eligible for a new CI check."""
    return POST_RESPONSE_DELAY if tag in {"WAIT_CI", "CONTINUE"} else None
