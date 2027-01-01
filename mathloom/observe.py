"""Passive, chronological evaluation and finite evidence with explicit scope."""

from collections import defaultdict
from dataclasses import dataclass
from enum import Enum
from typing import Any

from .budget import ResourceLimit, RunCancelled
from .core import Trace
from .watch import Frame, FrameProvenance, IDENTITY, Watch, compile_watches, default_watch_selection, watch_catalog


MAX_RETAINED_EVENTS = 2048


class Verdict(str, Enum):
    VERIFIED = "verified"
    DID_NOT_HOLD = "did_not_hold"
    INDETERMINATE = "indeterminate"


@dataclass(frozen=True)
class Event:
    ordinal: int
    source: str
    index: int | None
    value: Any
    key: str
    origin: str


@dataclass(frozen=True)
class Evidence:
    event: Event
    frame: str
    frame_kind: str
    transported: Any
    result: bool | None
    note: str = ""


@dataclass(frozen=True)
class Coverage:
    matched: int
    selected: int
    conclusive: int
    scope_complete: bool


@dataclass(frozen=True)
class Finding:
    watch_id: str
    source: str
    frame: str
    frame_kind: str
    quantifier: str
    verdict: Verdict
    evidence: tuple[Evidence, ...]
    explanation: str
    coverage: Coverage
    first_counterexample: Evidence | None
    property_id: str | None
    label: str
    frame_provenance: FrameProvenance
    origin_selector: str
    scope: str = "observed finite run only"
    evidence_kind: str = "finite_observation"


@dataclass(frozen=True)
class RuleCheck:
    event_key: str
    premise: bool | None
    derived: tuple[int, int] | None
    measured: tuple[int, int] | None
    agrees: bool | None


@dataclass(frozen=True)
class Dependency:
    rule_id: str
    version: int
    premise_watch_id: str | None
    conclusion_watch_id: str
    source: str
    quantifier: str
    origin_selector: str
    checks: tuple[RuleCheck, ...]
    status: str
    assumptions: tuple[str, ...]
    proof_steps: tuple[str, ...]
    scope: str = "aligned events in this finite run"


@dataclass(frozen=True)
class Run:
    halted_normally: bool
    result: Any
    error: str | None
    events: tuple[Event, ...]
    findings: tuple[Finding, ...]
    values: dict[str, Any]
    dependencies: tuple[Dependency, ...]
    status: str
    dropped_events: int


def _observe(event, watch):
    transported = None
    try:
        transported = watch.frame.transport(event.value)
        result = watch.predicate(transported)
        if result is not None and type(result) is not bool:
            raise TypeError("predicate must return bool or None")
        note = "" if result is not None else "predicate was inconclusive"
    except Exception as err:
        result, note = None, f"observer error: {type(err).__name__}: {err}"
    return Evidence(event, watch.frame.name, watch.frame.kind, transported, result, note)


def _finding(watch, evidence, matched, halted):
    retained = matched == len(evidence)
    complete = halted and retained
    if watch.quantifier == "terminal":
        selected = evidence[-1:] if complete else ()
    else:
        selected = evidence
    witness = next((item for item in selected if item.result is False), None)
    if witness is not None:
        verdict, reason = Verdict.DID_NOT_HOLD, "counterexample within selected run scope"
    elif not halted:
        verdict = Verdict.INDETERMINATE
        reason = ("terminal scope unavailable: run did not halt normally"
                  if watch.quantifier == "terminal" else "run aborted before the selected scope closed")
    elif not retained:
        verdict, reason = Verdict.INDETERMINATE, "event retention limit left the scope incomplete"
    elif not selected:
        verdict, reason = Verdict.INDETERMINATE, "no events matched this watch"
    elif any(item.result is None for item in selected):
        verdict, reason = Verdict.INDETERMINATE, "at least one selected observation was inconclusive"
    else:
        verdict, reason = Verdict.VERIFIED, "all selected observations checked true on a completed run"
    coverage = Coverage(matched, len(selected), sum(item.result is not None for item in selected), complete)
    provenance = watch.frame_provenance
    if provenance is None:
        provenance = FrameProvenance(None, None, None, None, None,
                                     "none" if watch.frame is IDENTITY else "unspecified")
    return Finding(watch.id, watch.source, watch.frame.name, watch.frame.kind, watch.quantifier,
                   verdict, evidence, reason, coverage, witness, watch.property_id,
                   watch.label or watch.id, provenance, watch.origin)


def _selected(finding):
    if finding.quantifier == "terminal":
        return finding.evidence[-1:] if finding.coverage.scope_complete else ()
    return finding.evidence


def _dependency(premise, conclusion):
    premise_by_event = {item.event.key: item for item in _selected(premise)} if premise else {}
    checks = []
    for item in _selected(conclusion):
        prerequisite = premise_by_event.get(item.event.key)
        status = prerequisite.result if prerequisite else None
        derived = None
        agrees = None
        if status is True:
            _, _, carry = item.event.value
            # In Z/3, both powers of 2 are their own multiplicative inverse.
            derived = (carry % 2, pow(2, carry, 3))
            if item.transported is not None and item.result is not None:
                agrees = item.transported == derived and item.result is True
        checks.append(RuleCheck(item.event.key, status, derived, item.transported, agrees))

    if any(check.agrees is False for check in checks):
        status = "conflict"
    elif premise is None:
        status = "missing_prerequisite"
    elif not premise.coverage.scope_complete or not conclusion.coverage.scope_complete:
        status = "scope_incomplete"
    elif not checks:
        status = "no_observations"
    elif any(check.premise is not True for check in checks):
        status = "prerequisite_unverified"
    elif any(check.agrees is None for check in checks):
        status = "observation_inconclusive"
    else:
        status = "checked_on_selected_events"

    return Dependency(
        "collatz.carry_identity_implies_parity_residue", 1,
        premise.watch_id if premise else None, conclusion.watch_id,
        conclusion.source, conclusion.quantifier, conclusion.origin_selector, tuple(checks), status,
        ("integer Collatz transition (previous, next, carry) with carry > 0",
         "exact carry identity checked on the same event in the native frame"),
        ("Reduce 3·previous + 1 = 2^carry·next modulo 3.",
         "2 is -1 modulo 3 and its powers are their own inverses.",
         "Therefore next mod 3 = (-1)^carry mod 3."),
    )


def _dependencies(findings):
    premises = {}
    for finding in findings:
        if finding.property_id == "carry_identity" and finding.frame_provenance.definition == "native":
            premises.setdefault((finding.source, finding.quantifier, finding.origin_selector), finding)
    for conclusion in findings:
        if (conclusion.property_id != "parity_residue" or
                conclusion.frame_provenance.definition != "parity_residue"):
            continue
        premise = premises.get((conclusion.source, conclusion.quantifier, conclusion.origin_selector))
        yield _dependency(premise, conclusion)


def execute_observed(diagram, inputs, watches, *, checkpoint=None, event_limit=MAX_RETAINED_EVENTS):
    """Run a diagram and retain bounded evidence independently of its execution budget."""
    watches = tuple(watches)
    if len({watch.id for watch in watches}) != len(watches):
        raise ValueError("duplicate watch ID")
    if type(event_limit) is not int or event_limit < 0:
        raise ValueError("invalid observation retention limit")
    events, values, live_traces = [], {}, set()
    evidence = {watch.id: [] for watch in watches}
    by_source = defaultdict(list)
    matched = defaultdict(int)
    dropped_events = 0
    for watch in watches:
        by_source[watch.source].append(watch)

    def emit(source, value, index, origin):
        nonlocal dropped_events
        matched[source, "any"] += 1
        matched[source, origin] += 1
        if len(events) >= event_limit:
            dropped_events += 1
            return
        key = source if index is None else f"{source}@{index}"
        event = Event(len(events), source, index, value, key, origin)
        events.append(event)
        for watch in by_source[source]:
            if watch.origin in ("any", origin):
                evidence[watch.id].append(_observe(event, watch))

    def on_trace_event(name, kind, value, index):
        live_traces.add(name)
        emit(f"{name}.{kind}", value, index, "execution")

    def on_value(name, value):
        values[name] = value
        emit(name, value, None, "completed_value")
        if isinstance(value, Trace) and name not in live_traces:
            origin = "trace_projection"
            for index, state in enumerate(value.states):
                emit(f"{name}.state", state, index, origin)
                if index:
                    carry = value.carries[index - 1]
                    emit(f"{name}.carry", carry, index, origin)
                    emit(f"{name}.transition", (value.states[index - 1], state, carry), index, origin)

    result, error, status = None, None, "completed"
    try:
        result = diagram.execute(inputs, on_value, on_trace_event=on_trace_event, checkpoint=checkpoint)
    except RunCancelled as err:
        status, error = "cancelled", str(err)
    except ResourceLimit as err:
        status, error = "budget_exceeded", str(err)
    except (ValueError, TypeError, KeyError, ArithmeticError) as err:
        status, error = "undefined", f"{type(err).__name__}: {err}"

    halted = status == "completed"
    findings = tuple(_finding(watch, tuple(evidence[watch.id]), matched[watch.source, watch.origin], halted)
                     for watch in watches)
    return Run(halted, result, error, tuple(events), findings, values,
               tuple(_dependencies(findings)), status, dropped_events)


def run_observed(diagram, watches, **inputs):
    return execute_observed(diagram, inputs, watches)
