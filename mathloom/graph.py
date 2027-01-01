"""A minimal acyclic, statically checked composition graph."""
from dataclasses import dataclass
from .infer import Box
from .core import valid

@dataclass(frozen=True)
class Node:
    name: str
    box: Box
    wires: dict[str,str]  # input port -> upstream output or external source

class Diagram:
    def __init__(self, inputs, nodes, output):
        self.inputs, self.nodes, self.output = dict(inputs), tuple(nodes), output
        available = dict(inputs)
        if any(not isinstance(n,str) or not n.isidentifier() for n in inputs):
            raise ValueError("external source names must be identifiers")
        for n in self.nodes:
            if not isinstance(n.name,str) or not n.name.isidentifier():
                raise ValueError("node names must be identifiers")
            if n.name in available: raise ValueError(f"duplicate node {n.name}")
            if set(n.wires) != set(n.box.inputs): raise ValueError(f"incomplete ports: {n.name}")
            for port,source in n.wires.items():
                if source not in available: raise ValueError(f"unknown or forward source: {source}")
                if available[source] != n.box.inputs[port]:
                    raise TypeError(f"incompatible wire {source} -> {n.name}.{port}")
            available[n.name] = n.box.output
        if output not in available: raise ValueError("unknown output")
        self.output_sort = available[output]

    def run(self, **inputs):
        return self.execute(inputs)

    def execute(self, inputs, on_value=None):
        """Execute the checked diagram; optional hook observes completed values."""
        if set(inputs)!=set(self.inputs) or not all(valid(s,inputs[n]) for n,s in self.inputs.items()):
            raise TypeError("diagram input contract violated")
        values = dict(inputs)
        if on_value is not None:
            for name,value in values.items(): on_value(name,value)
        for n in self.nodes:
            values[n.name] = n.box.run(**{p:values[src] for p,src in n.wires.items()})
            if on_value is not None: on_value(n.name,values[n.name])
        return values[self.output]
