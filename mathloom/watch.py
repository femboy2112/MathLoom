"""Versioned, declarative bindings to a closed observation registry."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable

from .core import INT, NAT, ODD, POS, Q, TRACE, valid
from .execution import TRACE_CALLS, term_source
from .graph import ModuleNode, PortRef, source_path
from .sorts import carry_identity


WATCH_SCHEMA = 2
MAX_WATCHES = 64
ORIGINS = ("any", "execution", "trace_projection", "completed_value")
BOUNDARY_COMPONENTS = frozenset({"module_input", "module_output"})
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
class ScopeSelector:
    kind: str = "run"
    path: str | None = None


RUN_SCOPE = ScopeSelector()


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
    scope: ScopeSelector = RUN_SCOPE

    def __post_init__(self):
        if self.quantifier not in ("all", "terminal"):
            raise ValueError("unsupported quantifier")
        if self.origin not in ORIGINS:
            raise ValueError("unsupported event origin")
        if (not isinstance(self.scope, ScopeSelector) or self.scope.kind not in ("run", "module", "source")
                or (self.scope.kind == "run" and self.scope.path is not None)
                or (self.scope.kind != "run" and (type(self.scope.path) is not str or not self.scope.path))):
            raise ValueError("unsupported watch scope")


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
    "zero": PropertyDefinition("Equals zero", (Q, *INTEGER_SORTS), lambda n: n == 0),
    "one": PropertyDefinition("Equals one", (Q, *INTEGER_SORTS), lambda n: n == 1),
})


@dataclass(frozen=True)
class RuleDefinition:
    id: str
    version: int
    event_sort: str
    premise: tuple[str, str]
    conclusion: tuple[str, str]
    derive: Callable[[Any], Any]
    assumptions: tuple[str, ...]
    proof_steps: tuple[str, ...]


def _derive_parity_residue(transition):
    _, _, carry = transition
    # In Z/3, both powers of 2 are their own multiplicative inverse.
    return carry % 2, pow(2, carry, 3)


def valid_observation(sort, value):
    if sort == TRANSITION:
        return (type(value) is tuple and len(value) == 3 and valid(ODD, value[0])
                and valid(ODD, value[1]) and valid(POS, value[2]))
    if sort == RESIDUE:
        return type(value) is int and 0 <= value < 3
    if sort == PARITY_RESIDUE:
        return (type(value) is tuple and len(value) == 2 and type(value[0]) is int
                and value[0] in (0, 1) and valid_observation(RESIDUE, value[1]))
    return valid(sort, value)


RULES = (
    RuleDefinition(
        "collatz.carry_identity_implies_parity_residue", 1, TRANSITION,
        ("carry_identity", "native"), ("parity_residue", "parity_residue"), _derive_parity_residue,
        ("integer Collatz transition (previous, next, carry) with carry > 0",
         "exact carry identity checked on the same event in the native frame"),
        ("Reduce 3·previous + 1 = 2^carry·next modulo 3.",
         "2 is -1 modulo 3 and its powers are their own inverses.",
         "Therefore next mod 3 = (-1)^carry mod 3."),
    ),
)

DEFAULT_WATCHES = (
    ("positive_odd", "state", "positive_odd", "native", "all", "Positive odd states"),
    ("strict_descent", "transition", "strict_descent", "native", "all", "Strict descent"),
    ("ternary_nonzero", "state", "nonzero", "mod3", "all", "Nonzero ternary residue"),
    ("carry_identity", "transition", "carry_identity", "native", "all", "Exact carry identity"),
    ("parity_residue", "transition", "parity_residue", "parity_residue", "all",
     "Carry parity and landing residue"),
    ("terminal_one", "state", "one", "native", "terminal", "Terminal state equals one"),
)


@dataclass(frozen=True)
class SourceDefinition:
    sort: object
    scopes: tuple[ScopeSelector, ...]
    component: str


def source_catalog(diagram):
    sources, trace_paths = {}, {}

    def add_trace(path, scopes, component, *, live=False):
        trace_paths[path] = (not live, component in BOUNDARY_COMPONENTS)
        for event, sort in (("state", ODD), ("carry", POS), ("transition", TRANSITION)):
            sources[f"{path}.{event}"] = SourceDefinition(sort, scopes, component)

    def visit_term(term, node, arguments, enclosing):
        if arguments and term.kind == "call" and term.value in TRACE_CALLS:
            path = term_source(node, arguments)
            add_trace(path, (*enclosing, ScopeSelector("source", path)), "node", live=True)
        for index, child in enumerate(term.args):
            visit_term(child, node, (*arguments, index), enclosing)

    def visit(current, segments, enclosing):
        for source, sort in current.source_sorts.items():
            path = "/".join((*segments, source_path(source)))
            scopes = enclosing
            component = "node"
            if isinstance(source, PortRef):
                module = "/".join((*segments, source.node))
                scopes = (*scopes, ScopeSelector("module", module))
                component = "module_output"
            elif source in current.inputs:
                component = "module_input" if segments else "graph_input"
            scopes = (*scopes, ScopeSelector("source", path))
            sources[path] = SourceDefinition(sort, scopes, component)
            if sort == TRACE:
                add_trace(path, scopes, component)

        for node in current.nodes:
            nested = (*segments, node.name)
            path = "/".join(nested)
            if isinstance(node, ModuleNode):
                module_scopes = (*enclosing, ScopeSelector("module", path))
                visit(node.module.body, nested, module_scopes)
            else:
                if node.box.term.kind == "call" and node.box.term.value in TRACE_CALLS:
                    trace_paths[path] = (False, False)
                visit_term(node.box.term, path, (), enclosing)

    if diagram is not None:
        visit(diagram, (), (RUN_SCOPE,))
    return sources, trace_paths


def default_watch_selection(diagram, *, limit=MAX_WATCHES):
    """Keep a complete watch group per trace and report every omitted source."""
    return _default_selection(diagram, source_catalog(diagram)[1], limit)


def _default_selection(diagram, trace_paths, limit):
    if type(limit) is not int or not 0 <= limit <= MAX_WATCHES:
        raise ValueError(f"watch limit must be between 0 and {MAX_WATCHES}")
    if diagram is None:
        return {"limit": limit, "included_sources": [], "omitted_sources": []}

    def owner(source):
        return source_path(source).partition("/")[0]

    dependencies = {node.name: tuple(map(owner, node.wires.values())) for node in diagram.nodes}
    outputs = diagram.output.values() if isinstance(diagram.output, Mapping) else (diagram.output,)
    pending = list(map(owner, outputs))
    on_output_path = set()
    while pending:
        source = pending.pop()
        if source not in on_output_path:
            on_output_path.add(source)
            pending.extend(dependencies.get(source, ()))

    trace_sources = sorted(trace_paths, key=lambda source: (source.partition("/")[0] not in on_output_path,
                                                            *trace_paths[source], source))
    groups = limit // len(DEFAULT_WATCHES)
    return {"limit": limit, "included_sources": trace_sources[:groups], "omitted_sources": trace_sources[groups:]}


def watch_catalog(diagram=None, *, limit=MAX_WATCHES):
    """Supply labels and the same input contracts used by the watch compiler."""
    sources, trace_paths = source_catalog(diagram)
    scopes = {RUN_SCOPE, *(scope for source in sources.values() for scope in source.scopes)}
    return {
        "schema": WATCH_SCHEMA,
        "supported_schemas": [1, WATCH_SCHEMA],
        "quantifiers": ["all", "terminal"],
        "origins": list(ORIGINS),
        "default_selection": _default_selection(diagram, trace_paths, limit),
        "sources": {name: source.sort for name, source in sources.items() if isinstance(source.sort, str)},
        "source_components": {name: source.component for name, source in sources.items()
                              if isinstance(source.sort, str)},
        "scopes": [_scope_data(scope) for scope in sorted(scopes, key=lambda scope: (scope.kind, scope.path or ""))],
        "source_scopes": {name: [_scope_data(scope) for scope in source.scopes]
                          for name, source in sources.items() if isinstance(source.sort, str)},
        "predicates": [{"id": name, "version": 1, "label": prop.label, "sorts": list(prop.sorts)}
                       for name, prop in PROPERTIES.items()],
        "frames": [{"id": name, "version": 1, "kind": frame.frame.kind,
                    "input_sorts": frame.input_sorts, "output_sort": frame.output_sort,
                    "transport": frame.formula, "information_loss": frame.information_loss}
                   for name, frame in FRAMES.items()],
        "rules": [{"id": rule.id, "version": rule.version, "event_sort": rule.event_sort,
                   "prerequisite": dict(zip(("predicate", "frame"), rule.premise)),
                   "conclusion": dict(zip(("predicate", "frame"), rule.conclusion)),
                   "alignment": "same event identity and scope"} for rule in RULES],
    }


def _scope_data(scope):
    return {"kind": scope.kind} if scope.path is None else {"kind": scope.kind, "path": scope.path}


def _defaults(sources):
    for node in sources:
        for suffix, event, predicate, frame, quantifier, label in DEFAULT_WATCHES:
            yield {
                "schema": WATCH_SCHEMA, "id": f"{node}.{suffix}", "source": f"{node}.{event}",
                "predicate": predicate, "frame": frame, "quantifier": quantifier,
            }, label


def compile_watches(diagram, specs=None, *, limit=MAX_WATCHES):
    """Bind declarative watches to known source types, frames, and predicates."""
    sources, trace_paths = source_catalog(diagram)
    if specs is None:
        selection = _default_selection(diagram, trace_paths, limit)
        requested = _defaults(selection["included_sources"])
    elif type(specs) is list and type(limit) is int and len(specs) <= limit <= MAX_WATCHES:
        requested = ((spec, None) for spec in specs)
    else:
        raise ValueError(f"expected an array of at most {limit} watches")

    watches = []
    ids = set()
    fields = {"schema", "id", "source", "predicate", "frame", "quantifier"}
    for spec, label in requested:
        if type(spec) is not dict or not fields <= spec.keys() <= fields | {"origin", "scope"}:
            raise ValueError("invalid watch fields")
        if type(spec["schema"]) is not int or spec["schema"] not in (1, WATCH_SCHEMA):
            raise ValueError("unsupported watch schema")
        if spec["schema"] == 1 and "scope" in spec:
            raise ValueError("explicit scope requires watch schema 2")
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
        definition = sources[source]
        scope = _scope(spec.get("scope", {"kind": "run"}), definition)
        sort = definition.sort
        if frame.input_sorts is not None and sort not in frame.input_sorts:
            raise TypeError(f"{id_}: frame {spec['frame']} cannot transport {sort}")
        transported_sort = sort if frame.output_sort is None else frame.output_sort
        if transported_sort not in prop.sorts:
            raise TypeError(f"{id_}: predicate {spec['predicate']} cannot observe {transported_sort}")
        provenance = FrameProvenance(spec["frame"], 1, sort, transported_sort,
                                     frame.formula, frame.information_loss)
        watches.append(Watch(id_, source, prop.predicate, frame.frame, spec["quantifier"],
                             spec["predicate"], provenance, label or prop.label,
                             spec.get("origin", "any"), scope))
    return tuple(watches)


def _scope(raw, definition):
    if raw == {"kind": "run"}:
        return RUN_SCOPE
    if (type(raw) is not dict or set(raw) != {"kind", "path"}
            or raw["kind"] not in ("module", "source") or type(raw["path"]) is not str):
        raise ValueError("invalid watch scope")
    selector = ScopeSelector(raw["kind"], raw["path"])
    if selector not in definition.scopes:
        raise ValueError("watch scope does not contain its source")
    return selector
