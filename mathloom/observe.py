"""Run-local, passive property observers with explicit scope and frame transport.

Predicate callbacks are trusted prototype extensions; this module does not
execute user code supplied as strings. Verified means a finite run-local
judgment, not a theorem about all possible inputs or future executions.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Any
from .core import Trace

class Verdict(str,Enum):
    VERIFIED = "verified"
    DID_NOT_HOLD = "did_not_hold"
    INDETERMINATE = "indeterminate"

@dataclass(frozen=True)
class Frame:
    name: str
    kind: str   # identity, coordinate, quotient, or observable
    transport: Callable[[Any],Any]

IDENTITY = Frame("native","identity",lambda x:x)

@dataclass(frozen=True)
class Watch:
    id: str
    source: str
    predicate: Callable[[Any],bool|None]
    frame: Frame = IDENTITY
    quantifier: str = "all"  # all matching events or terminal matching event

    def __post_init__(self):
        if self.quantifier not in ("all","terminal"):
            raise ValueError("unsupported quantifier")

@dataclass(frozen=True)
class Event:
    ordinal: int
    source: str
    index: int | None
    value: Any

@dataclass(frozen=True)
class Evidence:
    event: Event
    frame: str
    frame_kind: str
    transported: Any
    result: bool | None
    note: str = ""

@dataclass(frozen=True)
class Finding:
    watch_id: str
    source: str
    frame: str
    frame_kind: str
    quantifier: str
    verdict: Verdict
    evidence: tuple[Evidence,...]
    explanation: str
    scope: str = "observed finite run only"

@dataclass(frozen=True)
class Run:
    halted_normally: bool
    result: Any
    error: str | None
    events: tuple[Event,...]
    findings: tuple[Finding,...]

def run_observed(diagram, watches, **inputs):
    watches=tuple(watches)
    if len({w.id for w in watches}) != len(watches):
        raise ValueError("duplicate watch ID")
    events = []
    evidence = {w.id:[] for w in watches}

    def emit(source,value,index=None):
        e = Event(len(events),source,index,value)
        events.append(e)
        for w in watches:
            if w.source != source: continue
            transported = None
            try:
                transported = w.frame.transport(value)
                result = w.predicate(transported)
                if result is not None and type(result) is not bool:
                    raise TypeError("predicate must return bool or None")
                note = "" if result is not None else "predicate was inconclusive"
            except Exception as err:
                result,note = None,f"observer error: {type(err).__name__}: {err}"
            evidence[w.id].append(Evidence(e,w.frame.name,w.frame.kind,transported,result,note))

    def on_value(name,value):
        emit(name,value)
        # An internally produced trace is expanded at node completion.
        # Not a claim of live mid-node instrumentation.
        if isinstance(value,Trace):
            for i,n in enumerate(value.states):
                emit(name+".state",n,i)
                if i:
                    a=value.carries[i-1]
                    emit(name+".carry",a,i)
                    emit(name+".transition",(value.states[i-1],n,a),i)

    result,error=None,None
    try:
        result=diagram.execute(inputs,on_value)
        halted=True
    except (ValueError,TypeError,KeyError,ArithmeticError) as err:
        halted=False
        error=f"{type(err).__name__}: {err}"

    def finish(w):
        es=tuple(evidence[w.id])
        selected=es[-1:] if w.quantifier=="terminal" else es
        if w.quantifier=="terminal" and not halted:
            verdict=Verdict.INDETERMINATE
            reason="terminal scope unavailable: run did not halt normally"
        elif any(e.result is False for e in selected):
            verdict=Verdict.DID_NOT_HOLD
            reason="counterexample within selected run scope"
        elif not halted:
            verdict=Verdict.INDETERMINATE
            reason="run aborted before the selected scope closed"
        elif not selected:
            verdict=Verdict.INDETERMINATE
            reason="no events matched this watch"
        elif any(e.result is None for e in selected):
            verdict=Verdict.INDETERMINATE
            reason="at least one selected observation was inconclusive"
        else:
            verdict=Verdict.VERIFIED
            reason="all selected observations checked true on a completed run"
        # Preserve every observation, including nonterminal ones;
        # selected scope is recorded independently.
        return Finding(w.id,w.source,w.frame.name,w.frame.kind,w.quantifier,
                       verdict,es,reason)

    return Run(halted,result,error,tuple(events),tuple(finish(w) for w in watches))
