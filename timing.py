"""Polling policy and explicit AI marker routing."""
POLL_INTERVAL = 30

def response_action(tag):
    """No fixed post-response delay; unknown states fail closed."""
    if tag == "WAIT_CI":
        return "monitor"
    if tag == "CONTINUE":
        return "manual"
    return "stop"
