"""Acyclic, statically checked composition with strict value transport."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from .budget import checkpoint as check_budget
from .core import check_value
from .infer import Box, analyze_diagram
from .primitives import V1_IDS
from .sorts import Q, V1_SORTS, Sort, known, valid


@dataclass(frozen=True)
class Node:
    name: str
    box: Box
    wires: dict[str, str]

    def __post_init__(self):
        object.__setattr__(self, "wires", MappingProxyType(dict(self.wires)))


def _old_term(term):
    return (term.sort in V1_SORTS and
            (term.kind == "input" or (term.kind == "constant" and term.sort == Q)
             or (term.kind == "call" and term.value in V1_IDS and
                 all(_old_term(arg) for arg in term.args))))


@dataclass(frozen=True, init=False, eq=False)
class Diagram:
    inputs: Mapping[str, Sort]
    nodes: tuple[Node, ...]
    output: str | Mapping[str, str]
    output_sort: Sort | Mapping[str, Sort]
    source_sorts: Mapping[str, Sort]
    schema: int

    def __init__(self, inputs, nodes, output, *, schema=None):
        if any(not isinstance(name, str) or not name.isidentifier() or not known(sort)
               for name, sort in inputs.items()):
            raise ValueError("invalid external source declaration")
        inputs = dict(inputs)
        nodes = tuple(nodes)
        available = dict(inputs)
        for node in nodes:
            if not isinstance(node.name, str) or not node.name.isidentifier():
                raise ValueError("node names must be identifiers")
            if node.name in available:
                raise ValueError(f"duplicate node {node.name}")
            if set(node.wires) != set(node.box.inputs):
                raise ValueError(f"incomplete ports: {node.name}")
            for port, source in node.wires.items():
                if type(source) is not str or source not in available:
                    raise ValueError(f"unknown or forward source: {source}")
                if available[source] != node.box.inputs[port]:
                    raise TypeError(f"incompatible wire {source} -> {node.name}.{port}: "
                                    f"{available[source]} -> {node.box.inputs[port]}")
            available[node.name] = node.box.output
        if type(output) is str:
            if output not in available:
                raise ValueError("unknown output")
            output_sort = available[output]
        else:
            if not isinstance(output, Mapping):
                raise ValueError("invalid named outputs")
            named = dict(output)
            if not named or any(not isinstance(name, str) or not name.isidentifier()
                                or type(source) is not str or source not in available
                                for name, source in named.items()):
                raise ValueError("invalid named outputs")
            output = MappingProxyType(named)
            output_sort = MappingProxyType({name: available[source] for name, source in named.items()})

        v1_compatible = (isinstance(output, str)
                         and all(sort in V1_SORTS for sort in inputs.values())
                         and all(all(sort in V1_SORTS for sort in node.box.inputs.values())
                                 and _old_term(node.box.term) for node in nodes))
        if schema is None:
            schema = 1 if v1_compatible else 2
        if type(schema) is not int or schema not in (1, 2) or (schema == 1 and not v1_compatible):
            raise ValueError("unsupported diagram schema for these sources and terms")
        object.__setattr__(self, "inputs", MappingProxyType(inputs))
        object.__setattr__(self, "nodes", nodes)
        object.__setattr__(self, "output", output)
        object.__setattr__(self, "output_sort", output_sort)
        object.__setattr__(self, "source_sorts", MappingProxyType(available))
        object.__setattr__(self, "schema", schema)

    def run(self, **inputs):
        return self.execute(inputs)

    def execute(self, inputs, on_value=None, *, on_trace_event=None, checkpoint=None):
        """Evaluate all nodes in order, emitting completed values and live trace events."""
        check_budget()
        if checkpoint is not None and checkpoint is not check_budget:
            checkpoint()
        if set(inputs) != set(self.inputs):
            raise TypeError("diagram input contract violated")
        values = dict(inputs)
        for name, sort in self.inputs.items():
            check_value(values[name])
            if not valid(sort, values[name]):
                raise TypeError(f"diagram input {name}: expected {sort}")
        if on_value is not None:
            for name in sorted(self.inputs):
                on_value(name, values[name])
        for node in self.nodes:
            check_budget()
            if checkpoint is not None and checkpoint is not check_budget:
                checkpoint()

            def emit(kind, value, index):
                on_trace_event(node.name, kind, value, index)

            values[node.name] = node.box.execute({
                port: values[source] for port, source in node.wires.items()
            }, on_trace_event=emit if on_trace_event is not None else None, checkpoint=checkpoint)
            if on_value is not None:
                on_value(node.name, values[node.name])
        if isinstance(self.output, str):
            return values[self.output]
        return {name: values[source] for name, source in self.output.items()}

    def analyze(self, *, fixed_inputs=None):
        return analyze_diagram(self, fixed_inputs=fixed_inputs)
