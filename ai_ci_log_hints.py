"""Conservative classification of untrusted job logs; no raw text output.

Categories are hints, not proof of root cause or step attribution. A log can
contain arbitrary attacker-controlled strings. Never dispatch based on hints.
"""
from dataclasses import dataclass
import re

_RULES = (
    ("test", re.compile(rb"\b(?:AssertionError|FAILED \(failures=|test failed)\b", re.I)),
    ("compile", re.compile(rb"\b(?:SyntaxError|IndentationError|compilation failed)\b", re.I)),
    ("dependency", re.compile(rb"\b(?:ModuleNotFoundError|No matching distribution found)\b", re.I)),
    ("security", re.compile(rb"\b(?:vulnerability found|security audit failed)\b", re.I)),
    ("infrastructure", re.compile(rb"\b(?:connection timed out|no space left on device)\b", re.I)),
)

@dataclass(frozen=True)
class LogHints:
    categories: tuple[str, ...]
    step_attribution_verified: bool = False
    root_cause_verified: bool = False
    automatic_fix_allowed: bool = False

def classify_job_log(data):
    if type(data) is not bytes or not 0 < len(data) <= 2 * 1024 * 1024:
        raise ValueError("invalid log input")
    # Only fixed vocabulary leaves the trust boundary, not substrings,
    # filenames, URLs, identifiers, commands, or purported redacted text.
    return LogHints(tuple(sorted(name for name, pattern in _RULES if pattern.search(data))))
