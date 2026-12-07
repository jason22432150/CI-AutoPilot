"""Offline fault descriptions; no retry, remote cancellation or bypass."""
from enum import Enum
from dataclasses import dataclass


class FaultKind(str, Enum):
    UNKNOWN = "unknown"
    TIMEOUT = "timeout"
    NETWORK = "network"
    PERMISSION = "permission"
    QUOTA = "quota"


@dataclass(frozen=True)
class FaultDecision:
    kind: FaultKind
    requires_manual_review: bool = True
    automatic_retry: bool = False


def assess_fault(kind):
    """Unknown or malformed fault codes also require a safe pause."""
    if type(kind) is not FaultKind:
        kind = FaultKind.UNKNOWN
    return FaultDecision(kind)
