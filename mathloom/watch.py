"""Versioned, declarative bindings to a closed observation registry."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable

from .core import INT, NAT, ODD, POS, Q, TRACE
from .sorts import carry_identity


WATCH_SCHEMA = 1
MAX_WATCHES = 64
ORIGINS = ("any", "execution", "trace_projection", "completed_value")
TRANSITION = "CollatzTransition"
RESIDUE = "ResidueModulo3"
PARITY_RESIDUE = "CarryParityLandingResidue"
INTEGER_SORTS = (INT, NAT, ODD, POS)


@dataclass(frozen=True)
class FrameProvenance:
    definition: str | None
    version: int | None
    input_sort: str | None
    output_sort: str | None
    transport: str | None
    information_loss: str


@dataclass(frozen=True)
class Frame:
    name: str
    kind: str
    transport: Callable[[Any], Any]


IDENTITY = Frame("native", "identity", lambda x: x)


@dataclass(frozen=True)
class Watch:
    id: str
    source: str
    predicate: Callable[[Any], bool | None]
    frame: Frame = IDENTITY
    quantifier: str = "all"
    property_id: str | None = None
    frame_provenance: FrameProvenance | None = None
    label: str | None = None
    origin: str = "any"

    def __post_init__(self):
        if self.quantifier not in ("all", "terminal"):
            raise ValueError("unsupported quantifier")
        if self.origin not in ORIGINS:
            raise ValueError("unsupported event origin")


@dataclass(frozen=True)
class FrameDefinition:
    frame: Frame
    input_sorts: tuple[str, ...] | None
    output_sort: str | None
    formula: str
    information_loss: str


FRAMES = MappingProxyType({
    "native": FrameDefinition(IDENTITY, None, None, "x ↦ x", "none"),
    "mod3": FrameDefinition(Frame("mod3", "quotient", lambda n: n % 3),
                            INTEGER_SORTS, RESIDUE, "n ↦ n mod 3", "many-to-one"),
    "parity_residue": FrameDefinition(
        Frame("parity_residue", "observable", lambda t: (t[2] % 2, t[1] % 3)),
        (TRANSITION,), PARITY_RESIDUE,
        "(previous, next, carry) ↦ (carry mod 2, next mod 3)", "many-to-one"),
})


@dataclass(frozen=True)
class PropertyDefinition:
    label: str
    sorts: tuple[str, ...]
    predicate: Callable[[Any], bool]


PROPERTIES = MappingProxyType({
    "positive_odd": PropertyDefinition("Positive and odd", INTEGER_SORTS,
                                       lambda n: n > 0 and n % 2 == 1),
    "strict_descent": PropertyDefinition("Strict descent", (TRANSITION,),
                                          lambda t: t[1] < t[0]),
    "carry_identity": PropertyDefinition("Exact carry identity", (TRANSITION,),
                                         lambda t: carry_identity(*t)),
    "parity_residue": PropertyDefinition("Carry parity and landing residue", (PARITY_RESIDUE,),
                                          lambda p: p[1] == (-1) ** p[0] % 3),
    "nonzero": PropertyDefinition("Nonzero", (Q, RESIDUE, *INTEGER_SORTS), lambda n: n != 0),
    "one": PropertyDefinition("Equals one", (Q, *INTEGER_SORTS), lambda n: n == 1),
})

DEFAULT_WATCHES = (
    ("positive_odd", "state", "positive_odd", "native", "all", "Positive odd states"),
    ("strict_descent", "transition", "strict_descent", "native", "all", "Strict descent"),
    ("ternary_nonzero", "state", "nonzero", "mod3", "all", "Nonzero ternary residue"),
    ("carry_identity", "transition", "carry_identity", "native", "all", "Exact carry identity"),
    ("parity_residue", "transition", "parity_residue", "parity_residue", "all",
     "Carry parity and landing residue"),
    ("terminal_one", "state", "one", "native", "terminal", "Terminal state equals one"),
)


def _sources(diagram):
    sources = dict(diagram.source_sorts)
    for name, sort in diagram.source_sorts.items():
        if sort == TRACE:
            sources[f"{name}.state"] = ODD
            sources[f"{name}.carry"] = POS
            sources[f"{name}.transition"] = TRANSITION
    return sources


def default_watch_selection(diagram, *, limit=MAX_WATCHES):
    """Keep a complete watch group per trace and report every omitted source."""
    if type(limit) is not int or not 0 <= limit <= MAX_WATCHES:
        raise ValueError(f"watch limit must be between 0 and {MAX_WATCHES}")
    if diagram is None:
        return {"limit": limit, "included_sources": [], "omitted_sources": []}

    dependencies = {node.name: node.wires.values() for node in diagram.nodes}
    pending = [diagram.output] if isinstance(diagram.output, str) else list(diagram.output.values())
    on_output_path = set()
    while pending:
        source = pending.pop()
        if source not in on_output_path:
            on_output_path.add(source)
            pending.extend(dependencies.get(source, ()))

    trace_sources = sorted((name for name, sort in diagram.source_sorts.items() if sort == TRACE),
                           key=lambda source: (source not in on_output_path, source))
    groups = limit // len(DEFAULT_WATCHES)
    return {"limit": limit, "included_sources": trace_sources[:groups], "omitted_sources": trace_sources[groups:]}


def watch_catalog(diagram=None, *, limit=MAX_WATCHES):
    """Supply labels and the same input contracts used by the watch compiler."""
    sources = _sources(diagram) if diagram is not None else {}
    return {
        "schema": WATCH_SCHEMA,
        "quantifiers": ["all", "terminal"],
        "origins": list(ORIGINS),
        "default_selection": default_watch_selection(diagram, limit=limit),
        "sources": {name: sort for name, sort in sources.items() if isinstance(sort, str)},
        "predicates": [{"id": name, "version": 1, "label": prop.label, "sorts": list(prop.sorts)}
                       for name, prop in PROPERTIES.items()],
        "frames": [{"id": name, "version": 1, "kind": frame.frame.kind,
                    "input_sorts": frame.input_sorts, "output_sort": frame.output_sort,
                    "transport": frame.formula, "information_loss": frame.information_loss}
                   for name, frame in FRAMES.items()],
    }


def _defaults(sources):
    for node in sources:
        for suffix, event, predicate, frame, quantifier, label in DEFAULT_WATCHES:
            yield {
                "schema": WATCH_SCHEMA, "id": f"{node}.{suffix}", "source": f"{node}.{event}",
                "predicate": predicate, "frame": frame, "quantifier": quantifier,
            }, label


def compile_watches(diagram, specs=None, *, limit=MAX_WATCHES):
    """Bind declarative watches to known source types, frames, and predicates."""
    if specs is None:
        selection = default_watch_selection(diagram, limit=limit)
        requested = _defaults(selection["included_sources"])
    elif type(specs) is list and type(limit) is int and len(specs) <= limit <= MAX_WATCHES:
        requested = ((spec, None) for spec in specs)
    else:
        raise ValueError(f"expected an array of at most {limit} watches")

    sources = _sources(diagram)
    watches = []
    ids = set()
    fields = {"schema", "id", "source", "predicate", "frame", "quantifier"}
    for spec, label in requested:
        if type(spec) is not dict or not fields <= spec.keys() <= fields | {"origin"}:
            raise ValueError("invalid watch fields")
        if type(spec["schema"]) is not int or spec["schema"] != WATCH_SCHEMA:
            raise ValueError("unsupported watch schema")
        if any(type(spec[field]) is not str or not spec[field].strip()
               for field in fields - {"schema"}):
            raise ValueError("watch IDs, source, property, frame and quantifier must be strings")
        id_, source = spec["id"], spec["source"]
        if id_ in ids:
            raise ValueError(f"duplicate watch ID: {id_}")
        ids.add(id_)
        if source not in sources:
            raise ValueError(f"unknown watch source: {source}")
        prop, frame = PROPERTIES.get(spec["predicate"]), FRAMES.get(spec["frame"])
        if prop is None or frame is None:
            raise ValueError(f"{id_}: unknown watch predicate or frame")
        sort = sources[source]
        if frame.input_sorts is not None and sort not in frame.input_sorts:
            raise TypeError(f"{id_}: frame {spec['frame']} cannot transport {sort}")
        transported_sort = sort if frame.output_sort is None else frame.output_sort
        if transported_sort not in prop.sorts:
            raise TypeError(f"{id_}: predicate {spec['predicate']} cannot observe {transported_sort}")
        provenance = FrameProvenance(spec["frame"], 1, sort, transported_sort,
                                     frame.formula, frame.information_loss)
        watches.append(Watch(id_, source, prop.predicate, frame.frame, spec["quantifier"],
                             spec["predicate"], provenance, label or prop.label,
                             spec.get("origin", "any")))
    return tuple(watches)
