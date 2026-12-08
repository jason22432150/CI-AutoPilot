"""In-memory offline AUTO gate. Never dispatches or grants remote authority."""
from threading import RLock
from ai_events import AIState, Source, TurnScope, Observation, classify
from ai_signals import assess_signals
from autopilot import parse_status
from ai_faults import assess_fault


class TurnGate:
    """One active fixture turn. Sequence numbers are caller-supplied fixtures.

    No authenticated provenance, durable replay protection or remote actions.
    Keep the same gate alive across turns; restart recovery is a later task.
    """

    def __init__(self):
        self._lock = RLock()
        self._used_turns = set()
        self._scope = None
        self._state = AIState.UNKNOWN
        self._last_sequence = 0
        self._seen = set()
        self._submission = None
        self._completion = None
        self._consumed = False
        self._fault = None

    @property
    def fault(self):
        with self._lock:
            return self._fault

    @property
    def state(self):
        with self._lock:
            return self._state

    def begin(self, scope):
        if type(scope) is not TurnScope:
            raise ValueError("Invalid scope")
        with self._lock:
            if (self._fault is not None or scope in self._used_turns or
                    (self._scope is not None and not self._consumed
                     and self._state is not AIState.STOPPED)):
                return False
            self._used_turns.add(scope)
            self._scope = scope
            self._state = AIState.RESERVED
            self._last_sequence = 0
            self._seen.clear()
            self._submission = self._completion = None
            self._consumed = False
            return True

    def observe(self, event, sequence):
        with self._lock:
            if (self._fault is not None or self._scope is None or self._consumed
                    or self._state in (AIState.STOPPED, AIState.BLOCKED,
                                       AIState.RESPONSE_VERIFIED)
                    or type(event) is not Observation or event.scope != self._scope
                    or type(sequence) is not int or sequence <= self._last_sequence
                    or event.event_id in self._seen):
                return False
            assessment = classify(self._scope, event)
            state = assessment.state
            # An observed unknown event cannot establish a positive state.
            if state is AIState.UNKNOWN:
                return False
            if state is AIState.SUBMITTED:
                if self._state not in (AIState.RESERVED, AIState.SEND_UNCERTAIN):
                    return False
                self._submission = event
            elif state is AIState.RESPONSE_VERIFIED:
                if not assess_signals(self._scope, self._submission, event).completed:
                    return False
                self._completion = event
            elif state in (AIState.ACTIVE, AIState.WAITING_TOOL,
                           AIState.WAITING_APPROVAL, AIState.PENDING_CONFIRMATION):
                if self._submission is None:
                    return False
                if event.source is not Source.TOOL and event.source is not self._submission.source:
                    return False
            elif state is AIState.SEND_UNCERTAIN:
                if self._state is not AIState.RESERVED:
                    return False
            elif state not in (AIState.STOPPED, AIState.BLOCKED):
                return False
            self._state = state
            self._last_sequence = sequence
            self._seen.add(event.event_id)
            return True

    def consume(self, scope, completion_id, text):
        """Return an offline marker once, bound to the accepted completion.

        Text is a fixture provided by the caller, not cryptographically bound
        to the evidence. Never use this result to dispatch a real message.
        """
        with self._lock:
            if (self._fault is not None or type(scope) is not TurnScope or scope != self._scope
                    or self._consumed or self._state is not AIState.RESPONSE_VERIFIED
                    or self._completion is None
                    or completion_id != self._completion.event_id
                    or not isinstance(text, str)):
                return None
            tag = parse_status(text)
            if tag is None:
                return None
            self._consumed = True
            return tag

    def stop(self, scope):
        with self._lock:
            if type(scope) is not TurnScope or scope != self._scope:
                return False
            self._state = AIState.STOPPED
            return True

    def report_fault(self, scope, kind):
        """Latch the first matching fault, including after completion but before consume."""
        with self._lock:
            if (type(scope) is not TurnScope or scope != self._scope
                    or self._consumed or self._state is AIState.STOPPED
                    or self._fault is not None):
                return False
            self._fault = assess_fault(kind)
            self._state = AIState.BLOCKED
            return True
