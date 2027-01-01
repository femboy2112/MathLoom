"""Acyclic, statically checked composition with strict value transport."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re
from types import MappingProxyType

from .budget import checkpoint as check_budget
from .core import check_value
from .execution import term_source
from .infer import Box, analyze_diagram
from .primitives import V1_IDS, resolve_primitive
from .sorts import Q, V1_SORTS, Sort, known, valid


MAX_MODULE_DEPTH = 12
MAX_EXPANDED_NODES = 2048
MAX_EXPANDED_WORK = 24_000


def _identifier(value):
    return type(value) is str and value.isidentifier()


@dataclass(frozen=True)
class PortRef:
    """An explicit projection from one named output of a local module instance."""

    node: str
    port: str

    def __post_init__(self):
        if not _identifier(self.node) or not _identifier(self.port):
            raise ValueError("module output references need a valid instance and port name")

    def path(self):
        return self.node, f"@{self.port}"


SourceRef = str | PortRef


def source_path(source):
    return "/".join(source.path()) if isinstance(source, PortRef) else source


@dataclass(frozen=True)
class ModuleRef:
    id: str
    version: int
    sha256: str

    def __post_init__(self):
        if not _identifier(self.id) or len(self.id) > 80:
            raise ValueError("module definition ID must be an identifier of at most 80 characters")
        if type(self.version) is not int or not 1 <= self.version <= 2**31 - 1:
            raise ValueError("module version must be an integer between 1 and 2147483647")
        if type(self.sha256) is not str or not re.fullmatch("[0-9a-f]{64}", self.sha256):
            raise ValueError("module SHA-256 must be 64 lowercase hexadecimal digits")

    @property
    def key(self):
        return self.id, self.version


@dataclass(frozen=True)
class ModuleDefinition:
    ref: ModuleRef
    body: Diagram

    def __post_init__(self):
        if self.body.schema != 3 or not isinstance(self.body.output, Mapping):
            raise ValueError("module definitions require a hierarchical diagram with named outputs")

    @property
    def inputs(self):
        return self.body.inputs

    @property
    def outputs(self):
        return self.body.output_sort


@dataclass(frozen=True)
class Node:
    name: str
    box: Box
    wires: Mapping[str, SourceRef]

    def __post_init__(self):
        object.__setattr__(self, "wires", MappingProxyType(dict(self.wires)))


@dataclass(frozen=True)
class ModuleNode:
    name: str
    module: ModuleDefinition
    wires: Mapping[str, SourceRef]

    def __post_init__(self):
        object.__setattr__(self, "wires", MappingProxyType(dict(self.wires)))


@dataclass(frozen=True)
class EffectSite:
    source: str
    primitive: str
    domain: str
    effects: tuple[str, ...]


def _term_effects(term, origin, indexes=()):
    if term.kind != "call":
        return
    for index, arg in enumerate(term.args):
        yield from _term_effects(arg, origin, (*indexes, index))
    primitive = resolve_primitive(term.value, (arg.sort for arg in term.args))
    if primitive.effects or primitive.domain != "total":
        yield EffectSite(term_source(origin, indexes), primitive.id, primitive.domain, primitive.effects)


def _old_term(term):
    return (term.sort in V1_SORTS and
            (term.kind == "input" or (term.kind == "constant" and term.sort == Q)
             or (term.kind == "call" and term.value in V1_IDS and
                 all(_old_term(arg) for arg in term.args))))


def _term_work(term):
    return 1 + sum(_term_work(arg) for arg in term.args)


def _inferred_definitions(nodes):
    definitions = {}
    for node in nodes:
        if isinstance(node, ModuleNode):
            for definition in (*node.module.body.definitions.values(), node.module):
                key = definition.ref.key
                existing = definitions.setdefault(key, definition)
                if existing.ref != definition.ref:
                    raise ValueError(f"conflicting module definition {key}")
    return definitions


@dataclass(frozen=True, init=False, eq=False)
class Diagram:
    inputs: Mapping[str, Sort]
    nodes: tuple[Node | ModuleNode, ...]
    output: SourceRef | Mapping[str, SourceRef]
    output_sort: Sort | Mapping[str, Sort]
    source_sorts: Mapping[SourceRef, Sort]
    schema: int
    definitions: Mapping[tuple[str, int], ModuleDefinition]
    module_depth: int
    expanded_nodes: int
    expanded_work: int

    def __init__(self, inputs, nodes, output, *, schema=None, definitions=None):
        if any(not _identifier(name) or not known(sort) for name, sort in inputs.items()):
            raise ValueError("invalid external source declaration")
        inputs = dict(inputs)
        nodes = tuple(nodes)
        available = dict(inputs)
        names = set(inputs)
        resolved = _inferred_definitions(nodes)
        registry = resolved if definitions is None else dict(definitions)
        if any(key != definition.ref.key for key, definition in registry.items()):
            raise ValueError("module registry keys must match definition identities")
        if any(key not in registry or definition.ref != registry[key].ref
               for key, definition in resolved.items()):
            raise ValueError("module instances must be pinned to definitions in the registry")
        module_depth = 0
        expanded_nodes = len(nodes)
        expanded_work = len(inputs) + expanded_nodes

        for node in nodes:
            if not _identifier(node.name):
                raise ValueError("node names must be identifiers")
            if node.name in names:
                raise ValueError(f"duplicate node {node.name}")
            names.add(node.name)
            module = node.module if isinstance(node, ModuleNode) else None
            ports = module.inputs if module else node.box.inputs
            if set(node.wires) != set(ports):
                raise ValueError(f"incomplete ports: {node.name}")
            for port, source in node.wires.items():
                if not isinstance(source, (str, PortRef)) or source not in available:
                    raise ValueError(f"unknown or forward source: {source}")
                if available[source] != ports[port]:
                    raise TypeError(f"incompatible wire {source} -> {node.name}.{port}: "
                                    f"{available[source]} -> {ports[port]}")
            expanded_work += len(ports)
            if module:
                body = module.body
                module_depth = max(module_depth, body.module_depth + 1)
                expanded_nodes += body.expanded_nodes
                expanded_work += body.expanded_work + len(module.outputs)
                available.update({PortRef(node.name, port): sort for port, sort in module.outputs.items()})
            else:
                expanded_work += _term_work(node.box.term)
                available[node.name] = node.box.output

        if isinstance(output, (str, PortRef)):
            if output not in available:
                raise ValueError("unknown output")
            output_sort = available[output]
        else:
            if not isinstance(output, Mapping):
                raise ValueError("invalid named outputs")
            named = dict(output)
            if not named or any(not _identifier(name) or not isinstance(source, (str, PortRef))
                                or source not in available for name, source in named.items()):
                raise ValueError("invalid named outputs")
            output = MappingProxyType(named)
            output_sort = MappingProxyType({name: available[source] for name, source in named.items()})

        v3_required = bool(registry)
        v1_compatible = (not v3_required and type(output) is str
                         and all(sort in V1_SORTS for sort in inputs.values())
                         and all(all(sort in V1_SORTS for sort in node.box.inputs.values())
                                 and _old_term(node.box.term) for node in nodes))
        if schema is None:
            schema = 3 if v3_required else 1 if v1_compatible else 2
        if (type(schema) is not int or schema not in (1, 2, 3)
                or (schema == 1 and not v1_compatible) or (schema != 3 and v3_required)):
            raise ValueError("unsupported diagram schema for these sources and terms")
        if schema == 3 and (module_depth > MAX_MODULE_DEPTH or expanded_nodes > MAX_EXPANDED_NODES
                            or expanded_work > MAX_EXPANDED_WORK):
            raise ValueError("diagram exceeds expanded module depth, node, or work budget")

        object.__setattr__(self, "inputs", MappingProxyType(inputs))
        object.__setattr__(self, "nodes", nodes)
        object.__setattr__(self, "output", output)
        object.__setattr__(self, "output_sort", output_sort)
        object.__setattr__(self, "source_sorts", MappingProxyType(available))
        object.__setattr__(self, "schema", schema)
        object.__setattr__(self, "definitions", MappingProxyType(registry))
        object.__setattr__(self, "module_depth", module_depth)
        object.__setattr__(self, "expanded_nodes", expanded_nodes)
        object.__setattr__(self, "expanded_work", expanded_work)

    def run(self, **inputs):
        return self.execute(inputs)

    def execute(self, inputs, on_value=None, *, on_trace_event=None, on_scope_closed=None,
                checkpoint=None, _path=()):
        """Evaluate every scheduled node, including unselected partial nodes."""
        def mark_work():
            check_budget()
            if checkpoint is not None and checkpoint is not check_budget:
                checkpoint()

        def publish(path, value):
            source = "/".join(path)
            if on_value is not None:
                on_value(source, value)
            if on_scope_closed is not None:
                on_scope_closed("source", source)

        mark_work()
        if set(inputs) != set(self.inputs):
            raise TypeError("diagram input contract violated")
        values = dict(inputs)
        for name, sort in self.inputs.items():
            check_value(values[name])
            if not valid(sort, values[name]):
                raise TypeError(f"diagram input {name}: expected {sort}")
        for name in sorted(self.inputs):
            publish((*_path, name), values[name])
        for node in self.nodes:
            mark_work()
            path = (*_path, node.name)
            bindings = {port: values[source] for port, source in node.wires.items()}

            if isinstance(node, ModuleNode):
                outputs = node.module.body.execute(bindings, on_value, on_trace_event=on_trace_event,
                                                   on_scope_closed=on_scope_closed, checkpoint=checkpoint,
                                                   _path=path)
                for port in sorted(outputs):
                    ref = PortRef(node.name, port)
                    values[ref] = outputs[port]
                    publish((*_path, *ref.path()), outputs[port])
                if on_scope_closed is not None:
                    on_scope_closed("module", "/".join(path))
                continue

            values[node.name] = node.box.execute(bindings, on_trace_event=on_trace_event,
                                                 checkpoint=checkpoint, on_scope_closed=on_scope_closed,
                                                 source_path="/".join(path))
            publish(path, values[node.name])

        if not isinstance(self.output, Mapping):
            return values[self.output]
        return {name: values[source] for name, source in self.output.items()}

    def analyze(self, *, fixed_inputs=None):
        return analyze_diagram(self, fixed_inputs=fixed_inputs)

    def effect_sites(self, *, _path=()):
        """Locate declared effects and side conditions in eager execution order."""
        for node in self.nodes:
            check_budget()
            path = (*_path, node.name)
            if isinstance(node, ModuleNode):
                yield from node.module.body.effect_sites(_path=path)
            else:
                yield from _term_effects(node.box.term, "/".join(path))
