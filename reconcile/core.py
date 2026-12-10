"""Deterministic belief reduction. Gate computations and all effects are injected."""

import copy
import hashlib
import json


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > 512:
        raise ValueError("A bounded nonempty identifier is required")
    return value


def context(value):
    if not isinstance(value, dict) or set(value) != {
        "session",
        "reference",
        "generation",
    }:
        raise ValueError("Context needs exact session/reference/generation")
    identifier(value["session"])
    identifier(value["reference"])
    if type(value["generation"]) is not int or value["generation"] < 0:
        raise ValueError("Invalid reference generation")
    return copy.deepcopy(value)


class Reconciler:
    """Single-owner reducer; plans are descriptions, never executed actions.

    Confirmation means the declared gates passed, not physical identity or
    calibrated confidence. Replaying sources does not count as new corroboration.
    """

    def __init__(
        self, declaration, *, journal=None, max_events=10000, max_bytes=8 * 1024 * 1024
    ):
        if (
            type(max_events) is not int
            or type(max_bytes) is not int
            or min(max_events, max_bytes) < 1
        ):
            raise ValueError("Positive reducer budgets required")
        self._max_events, self._max_bytes = max_events, max_bytes
        self._used = len(canonical(declaration))
        if self._used > max_bytes:
            raise ValueError("Declaration byte budget exceeded")
        self._declaration = copy.deepcopy(declaration)
        if set(declaration) != {
            "entities",
            "unmatched_before_ask",
            "max_prompts_per_context",
        }:
            raise ValueError("Unknown or missing declaration fields")
        if (
            type(declaration["unmatched_before_ask"]) is not int
            or declaration["unmatched_before_ask"] < 1
            or type(declaration["max_prompts_per_context"]) is not int
            or declaration["max_prompts_per_context"] < 0
        ):
            raise ValueError(
                "Explicit nonnegative prompt budget and positive attempt count required"
            )
        if not isinstance(declaration["entities"], dict) or not declaration["entities"]:
            raise ValueError("Declare entities")
        for entity, spec in declaration["entities"].items():
            identifier(entity)
            if set(spec) != {"options", "required_gates"}:
                raise ValueError("Each entity needs options and required_gates")
            for field in ("options", "required_gates"):
                values = spec[field]
                if (
                    not isinstance(values, list)
                    or not values
                    or len(set(values)) != len(values)
                ):
                    raise ValueError("Declare distinct nonempty options and gates")
                for value in values:
                    identifier(value)
        self.declaration_id = hashlib.sha256(canonical(self._declaration)).hexdigest()
        self._context = None
        self._states = {entity: self._unknown() for entity in declaration["entities"]}
        self._events = {}
        self._sources = {}
        self._attempts = {entity: set() for entity in self._states}
        self._prompted = set()
        self._plans = []
        self._claims = {entity: {} for entity in self._states}
        self._journal = journal
        if journal is not None:
            journal.bind(self._declaration)
            for event in journal.events:
                self._apply(event)

    @staticmethod
    def _unknown():
        return {
            "status": "unknown",
            "option": None,
            "evidence": [],
            "reason": "no observation",
            "waiting_for": [],
            "committed_claim": None,
        }

    @classmethod
    def from_events(
        cls, declaration, events, *, max_events=10000, max_bytes=8 * 1024 * 1024
    ):
        """Re-derive a detached view of history, without a writer or effects.

        Construction is all-or-nothing to its caller. This uses the same reducer
        as journal resume; invalid history is never replaced by partial beliefs.
        """
        core = cls(declaration, max_events=max_events, max_bytes=max_bytes)
        for event in events:
            core._apply(json.loads(canonical(event)))
        return core

    def snapshot(self):
        return copy.deepcopy(
            {
                "declaration_id": self.declaration_id,
                "context": self._context,
                "entities": self._states,
            }
        )

    def plans(self):
        """Stable IDs permit caller deduplication; replay never re-executes an effect."""
        return copy.deepcopy(self._plans)

    def _plan(self, event, entity, kind, reason, **details):
        self._plans.append(
            {
                "id": f"{event['id']}:{entity}:{kind}",
                "event": event["id"],
                "entity": entity,
                "kind": kind,
                "reason": reason,
                **details,
            }
        )

    def submit(self, event):
        # Validate/reduce on a detached copy before writing the journal or changing state.
        event = json.loads(canonical(event))
        candidate = copy.deepcopy(self)
        candidate._journal = None
        changed = candidate._apply(event)
        if not changed:
            return False
        if self._journal is not None:
            self._journal.append(event)
        journal = self._journal
        self.__dict__.update(candidate.__dict__)
        self._journal = journal
        return True

    def __deepcopy__(self, memo):
        result = object.__new__(type(self))
        for key, value in self.__dict__.items():
            setattr(
                result, key, value if key == "_journal" else copy.deepcopy(value, memo)
            )
        return result

    def _apply(self, event):
        identifier(event.get("id"))
        if event["id"] in self._events:
            if self._events[event["id"]] != event:
                raise ValueError("Event ID collision")
            return False
        size = len(canonical(event))
        if len(self._events) >= self._max_events or self._used + size > self._max_bytes:
            raise ValueError("Reducer event/byte budget exhausted")
        kind = event.get("kind")
        if kind == "context":
            if set(event) != {"id", "kind", "context"}:
                raise ValueError("Unexpected context fields")
            new = context(event["context"])
            if new != self._context:
                for entity, state in self._states.items():
                    if state["evidence"]:
                        self._withdraw(event, entity, "reference context changed")
                self._context = new
                self._attempts = {entity: set() for entity in self._states}
                self._prompted.clear()
        elif kind in ("claim", "withdraw", "absence"):
            entity = event.get("entity")
            if entity not in self._states:
                raise ValueError("Entity is not declared")
            if context(event["context"]) != self._context:
                raise ValueError("Observation is outside the current reference context")
            sources = event.get("sources")
            if (
                not isinstance(sources, list)
                or not sources
                or len(set(sources)) != len(sources)
            ):
                raise ValueError("Evidence needs distinct source IDs")
            for source in sources:
                identifier(source)
                if source in self._sources and self._sources[source] != self._context:
                    raise ValueError(
                        "A source cannot be relabelled into another reference"
                    )
            if kind == "claim":
                self._claim(event, entity)
            else:
                if set(event) != {
                    "id",
                    "kind",
                    "entity",
                    "context",
                    "sources",
                    "reason",
                }:
                    raise ValueError("Unexpected withdrawal/absence fields")
                identifier(event["reason"])
                self._withdraw(event, entity, event["reason"])
                self._states[entity]["evidence"].append(event["id"])
                if kind == "absence":
                    self._states[entity]["status"] = "absent"
            for source in sources:
                self._sources[source] = copy.deepcopy(self._context)
        else:
            raise ValueError("Unknown event kind")
        self._used += size
        self._events[event["id"]] = copy.deepcopy(event)
        return True

    def _withdraw(self, event, entity, reason):
        state = self._states[entity]
        if state["committed_claim"] is not None:
            self._plan(event, entity, "retract", reason, claim=state["committed_claim"])
        state.update(
            status="stale",
            option=None,
            reason=reason,
            waiting_for=["fresh observation"],
            committed_claim=None,
        )
        self._claims[entity].clear()

    def _claim(self, event, entity):
        if set(event) != {"id", "kind", "entity", "context", "sources", "candidates"}:
            raise ValueError("Unexpected claim fields")
        spec, state = self._declaration["entities"][entity], self._states[entity]
        candidates = event["candidates"]
        if not isinstance(candidates, dict):
            raise TypeError("Candidate gates must be a mapping")
        passed, waiting = [], set()
        for option, gates in candidates.items():
            if option not in spec["options"] or not isinstance(gates, dict):
                raise ValueError("Candidate option is not declared")
            if set(gates) - set(spec["required_gates"]):
                raise ValueError("Gate is not declared")
            if any(
                value not in ("pass", "fail", "unknown") for value in gates.values()
            ):
                raise ValueError("Gate outcome must be pass/fail/unknown")
            if all(gates.get(g) == "pass" for g in spec["required_gates"]):
                passed.append(option)
            if "fail" not in gates.values():
                waiting.update(
                    g
                    for g in spec["required_gates"]
                    if gates.get(g, "unknown") == "unknown"
                )
        # Omitted declared options have not been tested; they cannot lose by omission.
        complete = set(candidates) == set(spec["options"])
        if not complete:
            waiting.add("evaluate remaining declared options")
        self._claims[entity][event["id"]] = (tuple(passed), tuple(waiting), complete)
        # Re-derive from the active claim set. A first commit is not a vote, and
        # a later agreeing claim cannot erase a retained contradictory claim.
        summaries = self._claims[entity]
        supported = sorted({p for values, _, _ in summaries.values() for p in values})
        combined_waiting = {w for _, waits, _ in summaries.values() for w in waits}
        all_complete = all(c for _, _, c in summaries.values())
        any_unmatched = any(
            c and not waits and not values for values, waits, c in summaries.values()
        )
        state["evidence"].append(event["id"])
        state["waiting_for"] = sorted(combined_waiting)
        if (
            all_complete
            and not combined_waiting
            and len(supported) == 1
            and not any_unmatched
        ):
            option = supported[0]
            previous = state["committed_claim"]
            representative = min(summaries)
            state.update(
                status="confirmed",
                option=option,
                committed_claim=representative,
                reason="active claims support one option with every required gate",
            )
            if previous != representative:
                self._plan(
                    event,
                    entity,
                    "commit",
                    state["reason"],
                    claim=representative,
                    option=option,
                    supersedes=previous,
                )
        else:
            unmatched = complete and not waiting and not passed
            previous = state["committed_claim"]
            if previous is not None:
                self._plan(
                    event,
                    entity,
                    "retract",
                    "active claim set no longer confirms one option",
                    claim=previous,
                )
            state.update(
                status="conflicting"
                if any_unmatched or len(supported) > 1
                else "hypothesised",
                option=None,
                committed_claim=None,
                reason="active claims disagree or match no declared option"
                if any_unmatched or len(supported) > 1
                else "unresolved candidate gates",
            )
            self._plan(event, entity, "hold", state["reason"])
            if unmatched:
                self._attempts[entity].add(tuple(sorted(event["sources"])))
                if (
                    len(self._attempts[entity])
                    >= self._declaration["unmatched_before_ask"]
                    and entity not in self._prompted
                    and len(self._prompted)
                    < self._declaration["max_prompts_per_context"]
                ):
                    self._prompted.add(entity)
                    self._plan(
                        event, entity, "ask", "check the declared options or placement"
                    )
        if state["status"] != "confirmed":
            self._plan(
                event,
                entity,
                "observe",
                "resolve the unconfirmed claim",
                gates=state["waiting_for"] or list(spec["required_gates"]),
            )
