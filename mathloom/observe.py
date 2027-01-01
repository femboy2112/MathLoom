"""Passive, chronological evaluation and finite evidence with explicit scope."""

from collections import defaultdict
from dataclasses import dataclass
from enum import Enum
from typing import Any
from uuid import uuid4

from .budget import ResourceLimit, RunCancelled
from .core import Trace
from .watch import (
    BOUNDARY_COMPONENTS, Frame, FrameProvenance, IDENTITY, RULES, RUN_SCOPE, ScopeSelector, Watch,
    compile_watches, default_watch_selection, source_catalog, valid_observation, watch_catalog,
)


MAX_RETAINED_EVENTS = 2048
EVENT_SCHEMA = 2


class Verdict(str, Enum):
    VERIFIED = "verified"
    DID_NOT_HOLD = "did_not_hold"
    INDETERMINATE = "indeterminate"


@dataclass(frozen=True)
class EventIdentity:
    schema: int
    run_id: str
    module_path: tuple[str, ...]
    node: str | None
    port: str | None
    term_path: tuple[int, ...]
    index: int | None
    kind: str
    origin: str
    component: str


@dataclass(frozen=True)
class Event:
    ordinal: int
    source: str
    index: int | None
    value: Any
    key: str
    origin: str
    sequence: int
    identity: EventIdentity


@dataclass(frozen=True)
class ScopeClosure:
    run_id: str
    sequence: int
    kind: str
    path: str | None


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
    scope_selector: ScopeSelector
    scope: str = "observed finite run only"
    evidence_kind: str = "finite_observation"


@dataclass(frozen=True)
class RuleCheck:
    event_key: str
    premise: bool | None
    derived: Any
    measured: Any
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
    scope_selector: ScopeSelector
    checks: tuple[RuleCheck, ...]
    status: str
    assumptions: tuple[str, ...]
    proof_steps: tuple[str, ...]
    scope: str = "aligned events in this finite run"
    evidence_kind: str = "finite_rule_check"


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
    run_id: str
    closures: tuple[ScopeClosure, ...]
    sink_error: str | None
    dropped_boundary_events: int


def _observe(event, watch):
    transported = None
    try:
        contract = watch.frame_provenance
        if contract is not None and not valid_observation(contract.input_sort, event.value):
            raise TypeError("event does not match the declared source sort")
        transported = watch.frame.transport(event.value)
        if contract is not None and not valid_observation(contract.output_sort, transported):
            raise TypeError("transport does not match its declared result sort")
        result = watch.predicate(transported)
        if result is not None and type(result) is not bool:
            raise TypeError("predicate must return bool or None")
        note = "" if result is not None else "predicate was inconclusive"
    except Exception as err:
        result, note = None, f"observer error: {type(err).__name__}: {err}"
    return Evidence(event, watch.frame.name, watch.frame.kind, transported, result, note)


def _finding(watch, evidence, matched, closed):
    retained = matched == len(evidence)
    complete = closed and retained
    if watch.quantifier == "terminal":
        selected = evidence[-1:] if complete else ()
    else:
        selected = evidence
    witness = next((item for item in selected if item.result is False), None)
    if witness is not None:
        verdict, reason = Verdict.DID_NOT_HOLD, "counterexample within selected run scope"
    elif not closed:
        verdict = Verdict.INDETERMINATE
        reason = ("terminal scope unavailable: selected scope did not close"
                  if watch.quantifier == "terminal" else "selected scope did not close")
    elif not retained:
        verdict, reason = Verdict.INDETERMINATE, "event retention limit left the scope incomplete"
    elif not selected:
        verdict, reason = Verdict.INDETERMINATE, "no events matched this watch"
    elif any(item.result is None for item in selected):
        verdict, reason = Verdict.INDETERMINATE, "at least one selected observation was inconclusive"
    else:
        verdict, reason = Verdict.VERIFIED, "all selected observations checked true in the closed scope"
    coverage = Coverage(matched, len(selected), sum(item.result is not None for item in selected), complete)
    provenance = watch.frame_provenance
    if provenance is None:
        provenance = FrameProvenance(None, None, None, None, None,
                                     "none" if watch.frame is IDENTITY else "unspecified")
    return Finding(watch.id, watch.source, watch.frame.name, watch.frame.kind, watch.quantifier,
                   verdict, evidence, reason, coverage, witness, watch.property_id,
                   watch.label or watch.id, provenance, watch.origin, watch.scope)


def _selected(finding):
    if finding.quantifier == "terminal":
        return finding.evidence[-1:] if finding.coverage.scope_complete else ()
    return finding.evidence


def _dependency(rule, premise, conclusion):
    premise_by_event = {item.event.identity: item for item in _selected(premise)} if premise else {}
    checks = []
    for item in _selected(conclusion):
        prerequisite = premise_by_event.get(item.event.identity)
        status = prerequisite.result if prerequisite else None
        derived = None
        agrees = None
        if status is True:
            derived = rule.derive(item.event.value)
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
        rule.id, rule.version, premise.watch_id if premise else None, conclusion.watch_id,
        conclusion.source, conclusion.quantifier, conclusion.origin_selector, conclusion.scope_selector,
        tuple(checks), status, rule.assumptions, rule.proof_steps,
    )


def _dependencies(findings):
    by_contract = {}
    for finding in findings:
        if finding.property_id is not None:
            by_contract.setdefault((_contract(finding), _alignment(finding)), finding)
    for conclusion in findings:
        for rule in RULES:
            if _contract(conclusion) == (*rule.conclusion, rule.event_sort):
                premise = by_contract.get(((*rule.premise, rule.event_sort), _alignment(conclusion)))
                yield _dependency(rule, premise, conclusion)


def _contract(finding):
    frame = finding.frame_provenance
    return finding.property_id, frame.definition, frame.input_sort


def _alignment(finding):
    return finding.source, finding.quantifier, finding.origin_selector, finding.scope_selector


def _event_identity(run_id, path, index, kind, origin, component):
    segments = path.split("/")
    arguments = []
    while segments[-1].isascii() and segments[-1].isdecimal():
        arguments.append(int(segments.pop()))
    node = segments[-1]
    if node.startswith("@"):
        return EventIdentity(EVENT_SCHEMA, run_id, tuple(segments[:-1]), None, node[1:], (),
                             index, kind, origin, component)
    return EventIdentity(EVENT_SCHEMA, run_id, tuple(segments[:-1]), node, None,
                         tuple(reversed(arguments)), index, kind, origin, component)


def execute_observed(diagram, inputs, watches, *, checkpoint=None, event_limit=MAX_RETAINED_EVENTS,
                     boundary_limit=None, run_id=None, on_event=None):
    """Deliver bounded live records and return the authoritative finite ledger."""
    watches = tuple(watches)
    if len({watch.id for watch in watches}) != len(watches):
        raise ValueError("duplicate watch ID")
    if type(event_limit) is not int or event_limit < 0:
        raise ValueError("invalid observation retention limit")
    if boundary_limit is None:
        boundary_limit = event_limit
    if type(boundary_limit) is not int or boundary_limit < 0:
        raise ValueError("invalid boundary observation retention limit")
    if run_id is None:
        run_id = uuid4().hex
    elif type(run_id) is not str or not run_id:
        raise ValueError("invalid observation run identity")
    events, values, live_traces = [], {}, set()
    closures, closed = [], set()
    sources = source_catalog(diagram)[0]
    evidence = {watch.id: [] for watch in watches}
    by_source = defaultdict(list)
    matched = defaultdict(int)
    limits = {"comparable": event_limit, "boundary": boundary_limit}
    retained = {"comparable": 0, "boundary": 0}
    dropped = {"comparable": 0, "boundary": 0}
    sequence = 0
    sink_error = None
    for watch in watches:
        by_source[watch.source].append(watch)

    def deliver(record):
        nonlocal sink_error
        if on_event is not None and sink_error is None:
            try:
                on_event(record)
            except Exception as error:
                sink_error = f"{type(error).__name__}: {error}"

    def on_scope_closed(kind, path):
        nonlocal sequence
        closure = ScopeClosure(run_id, sequence, kind, path)
        sequence += 1
        closed.add(ScopeSelector(kind, path))
        closures.append(closure)
        deliver(closure)

    def emit(path, kind, value, index, origin):
        nonlocal sequence
        current, sequence = sequence, sequence + 1
        source = path if kind == "value" else f"{path}.{kind}"
        matched[source, "any"] += 1
        matched[source, origin] += 1
        definition = sources.get(source)
        component = definition.component if definition is not None else "node"
        lane = "boundary" if component in BOUNDARY_COMPONENTS else "comparable"
        if retained[lane] >= limits[lane]:
            dropped[lane] += 1
            return
        retained[lane] += 1
        key = source if index is None else f"{source}@{index}"
        identity = _event_identity(run_id, path, index, kind, origin, component)
        event = Event(len(events), source, index, value, key, origin, current, identity)
        events.append(event)
        for watch in by_source[source]:
            if watch.origin in ("any", origin):
                evidence[watch.id].append(_observe(event, watch))
        deliver(event)

    def on_trace_event(name, kind, value, index):
        live_traces.add(name)
        emit(name, kind, value, index, "execution")

    def on_value(name, value):
        values[name] = value
        emit(name, "value", value, None, "completed_value")
        if isinstance(value, Trace) and name not in live_traces:
            origin = "trace_projection"
            for index, state in enumerate(value.states):
                emit(name, "state", state, index, origin)
                if index:
                    carry = value.carries[index - 1]
                    emit(name, "carry", carry, index, origin)
                    emit(name, "transition", (value.states[index - 1], state, carry), index, origin)

    result, error, status = None, None, "completed"
    try:
        result = diagram.execute(inputs, on_value, on_trace_event=on_trace_event,
                                 on_scope_closed=on_scope_closed, checkpoint=checkpoint)
        on_scope_closed(RUN_SCOPE.kind, RUN_SCOPE.path)
    except RunCancelled as err:
        status, error = "cancelled", str(err)
    except ResourceLimit as err:
        status, error = "budget_exceeded", str(err)
    except (ValueError, TypeError, KeyError, ArithmeticError) as err:
        status, error = "undefined", f"{type(err).__name__}: {err}"

    halted = status == "completed"
    findings = tuple(_finding(watch, tuple(evidence[watch.id]), matched[watch.source, watch.origin],
                              watch.scope in closed)
                     for watch in watches)
    return Run(halted, result, error, tuple(events), findings, values,
               tuple(_dependencies(findings)), status, dropped["comparable"], run_id, tuple(closures),
               sink_error, dropped["boundary"])


def run_observed(diagram, watches, **inputs):
    return execute_observed(diagram, inputs, watches)
