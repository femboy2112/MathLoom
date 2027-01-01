"""Canonical typed diagrams. The bootstrap v1 encoding remains stable."""

from collections.abc import Mapping
from fractions import Fraction
from hashlib import sha256
import json

from .budget import checkpoint
from .graph import (MAX_MODULE_DEPTH, Diagram, ModuleDefinition, ModuleNode,
                    ModuleRef, Node, PortRef)
from .infer import Box, MAX_LITERAL_DIGITS, MAX_TERM_DEPTH, Term
from .primitives import PRIMITIVES, V1_IDS, resolve_primitive
from .sorts import ATOMIC_SORTS, BOOL, CARRY, INT, NAT, ODD, POS, Q, TRACE, V1_SORTS, Product, Sequence

SCHEMA = 1
PRIMITIVE_SET = "mathloom.core.v0"
STRUCTURED_SCHEMA = 2
CURRENT_SCHEMA = 3
CURRENT_PRIMITIVE_SET = "mathloom.core.v1"
SORTS = V1_SORTS
_ENCODINGS = {SCHEMA: PRIMITIVE_SET, STRUCTURED_SCHEMA: CURRENT_PRIMITIVE_SET,
              CURRENT_SCHEMA: CURRENT_PRIMITIVE_SET}
_INTEGER_SORTS = frozenset((NAT, INT, POS, ODD))
MAX_BYTES = 1_000_000
MAX_DEPTH = MAX_TERM_DEPTH
MAX_SORT_DEPTH = 16
MAX_DEFINITIONS = 128
MODULE_FORMAT = "mathloom.module.v1"


def _keys(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ValueError(f"expected keys {sorted(keys)}")


def encode_sort(sort, *, _depth=0):
    if _depth > MAX_SORT_DEPTH:
        raise ValueError("sort is too deep")
    if isinstance(sort, Product):
        return {"product": [encode_sort(sort.left, _depth=_depth+1),
                            encode_sort(sort.right, _depth=_depth+1)]}
    if isinstance(sort, Sequence):
        return {"sequence": encode_sort(sort.element, _depth=_depth+1)}
    if type(sort) is str and sort in ATOMIC_SORTS:
        return sort
    raise ValueError("unknown sort")


def decode_sort(value, *, schema=CURRENT_SCHEMA, _depth=0):
    if type(schema) is not int or schema not in _ENCODINGS:
        raise ValueError("unsupported sort schema")
    if _depth > MAX_SORT_DEPTH:
        raise ValueError("sort is too deep")
    if type(value) is str:
        if value in (V1_SORTS if schema == SCHEMA else ATOMIC_SORTS):
            return value
    elif schema >= STRUCTURED_SCHEMA and type(value) is dict:
        def child(item):
            return decode_sort(item, schema=schema, _depth=_depth+1)

        if set(value) == {"product"}:
            product = value["product"]
            if type(product) is list and len(product) == 2:
                return Product(child(product[0]), child(product[1]))
        if set(value) == {"sequence"}:
            return Sequence(child(value["sequence"]))
    raise ValueError("invalid sort declaration")


def _sorts(value, schema):
    if type(value) is not dict or any(type(name) is not str or not name.isidentifier()
                                      for name in value):
        raise ValueError("invalid port declarations")
    return {name: decode_sort(sort, schema=schema) for name, sort in value.items()}


def encode_term(term):
    sort = encode_sort(term.sort)
    if term.kind == "constant":
        data = {"kind": "constant", "sort": sort}
        if sort == Q:
            number = Fraction(term.value)
            return dict(data, numerator=_encode_integer(number.numerator),
                        denominator=_encode_integer(number.denominator))
        if term.sort in _INTEGER_SORTS:
            return dict(data, value=_encode_integer(term.value))
        if sort == BOOL:
            return dict(data, value=term.value)
        raise ValueError("structured constant ports require a typed input or constructor")
    if term.kind == "input":
        return {"kind": "input", "sort": sort, "name": term.value}
    if term.kind == "call":
        return {"kind": "call", "sort": sort, "primitive": term.value,
                "args": [encode_term(arg) for arg in term.args]}
    raise ValueError("unknown term kind")


def _encode_integer(value):
    result = str(value)
    if len(result) > MAX_LITERAL_DIGITS:
        raise ValueError("integer constant exceeds the document digit limit")
    return result


def _integer_str(value):
    if type(value) is not str or not value or len(value) > MAX_LITERAL_DIGITS:
        raise ValueError("invalid exact integer encoding")
    digits = value.removeprefix("-")
    if not digits.isascii() or not digits.isdigit():
        raise ValueError("invalid exact integer encoding")
    number = int(value)
    if str(number) != value:
        raise ValueError("noncanonical integer encoding")
    return number


def _decode(term, ports, schema, depth=0):
    checkpoint()
    if depth > MAX_DEPTH or type(term) is not dict:
        raise ValueError("invalid or too-deep term")
    kind = term.get("kind")
    sort = decode_sort(term.get("sort"), schema=schema)
    if kind == "constant":
        if sort == Q:
            _keys(term, ("kind", "sort", "numerator", "denominator"))
            num, den = _integer_str(term["numerator"]), _integer_str(term["denominator"])
            if den <= 0:
                raise ValueError("invalid denominator")
            value = Fraction(num, den)
            if (value.numerator, value.denominator) != (num, den):
                raise ValueError("noncanonical rational encoding")
        elif schema >= STRUCTURED_SCHEMA and (sort in _INTEGER_SORTS or sort == BOOL):
            _keys(term, ("kind", "sort", "value"))
            value = term["value"] if sort == BOOL else _integer_str(term["value"])
        else:
            raise ValueError("constant sort mismatch")
        return Term(sort, "constant", value)
    if kind == "input":
        _keys(term, ("kind", "sort", "name"))
        name = term["name"]
        if type(name) is not str or name not in ports or ports[name] != sort:
            raise ValueError("input sort mismatch")
        return Term(sort, "input", name)
    if kind == "call":
        _keys(term, ("kind", "sort", "primitive", "args"))
        name, arguments = term["primitive"], term["args"]
        if type(name) is not str or type(arguments) is not list or len(arguments) > 3:
            raise ValueError("unknown primitive or invalid arguments")
        if schema == SCHEMA and name not in V1_IDS:
            raise ValueError("primitive requires semantic document v2 or is unknown")
        args = tuple(_decode(arg, ports, schema, depth+1) for arg in arguments)
        try:
            primitive = resolve_primitive(name, (arg.sort for arg in args))
        except TypeError as exc:
            raise ValueError(str(exc)) from exc
        if sort != primitive.output:
            raise ValueError("primitive sort mismatch")
        return Term(sort, "call", name, args)
    raise ValueError("unknown term kind")


def _encode_ports(ports):
    return {name: encode_sort(sort) for name, sort in ports.items()}


def encode_source(source):
    if isinstance(source, PortRef):
        return {"node": source.node, "port": source.port}
    if type(source) is str:
        return source
    raise ValueError("invalid source reference")


def decode_source(value, *, schema=CURRENT_SCHEMA):
    if type(value) is str:
        return value
    if schema == CURRENT_SCHEMA:
        _keys(value, ("node", "port"))
        return PortRef(value["node"], value["port"])
    raise ValueError("qualified module output requires semantic document v3")


def encode_module_ref(ref):
    return {"id": ref.id, "version": ref.version, "sha256": ref.sha256}


def _module_ref(raw):
    _keys(raw, ("id", "version", "sha256"))
    return ModuleRef(**raw)


def _encode_node(node):
    result = {"id": node.name, "wires": {port: encode_source(source) for port, source in node.wires.items()}}
    if isinstance(node, ModuleNode):
        result["module"] = encode_module_ref(node.module.ref)
    else:
        result["box"] = {"id": node.box.id, "inputs": _encode_ports(node.box.inputs),
                         "term": encode_term(node.box.term)}
    return result


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def definition_digest(definition):
    """Hash the versioned interface and body, including each exact dependency pin."""
    bare = {"id", "version", "inputs", "nodes", "outputs"}
    if type(definition) is not dict or set(definition) not in (bare, bare | {"sha256"}):
        raise ValueError("invalid module definition payload")
    payload = {"format": MODULE_FORMAT, "primitive_set": CURRENT_PRIMITIVE_SET,
               "definition": {key: definition[key] for key in bare}}
    return sha256(_canonical(payload).encode("utf-8")).hexdigest()


def encode_definition(definition):
    body = definition.body
    result = {**encode_module_ref(definition.ref), "inputs": _encode_ports(body.inputs),
              "nodes": [_encode_node(node) for node in body.nodes],
              "outputs": {name: {"sort": encode_sort(body.output_sort[name]), "source": encode_source(source)}
                          for name, source in body.output.items()}}
    if definition_digest(result) != definition.ref.sha256:
        raise ValueError(f"module definition digest mismatch: {definition.ref.id}@{definition.ref.version}")
    return result


def encode(diagram):
    output = diagram.output
    named = isinstance(output, Mapping)
    output = ({name: encode_source(source) for name, source in output.items()} if named
              else encode_source(output))
    data = {
        "schema": diagram.schema,
        "primitive_set": _ENCODINGS[diagram.schema],
        "inputs": _encode_ports(diagram.inputs),
        "nodes": [_encode_node(node) for node in diagram.nodes],
        "output": output,
    }
    if diagram.schema == CURRENT_SCHEMA:
        data["definitions"] = [encode_definition(diagram.definitions[key])
                               for key in sorted(diagram.definitions)]
        data["output"] = {"named" if named else "single": output}
    return data


def _decode_nodes(raw_nodes, schema, resolve=None):
    if type(raw_nodes) is not list:
        raise ValueError("diagram nodes must be an array")
    nodes = []
    for raw in raw_nodes:
        checkpoint()
        if type(raw) is not dict:
            raise ValueError("invalid node")
        module = "module" in raw
        _keys(raw, ("id", "module" if module else "box", "wires"))
        if type(raw["id"]) is not str or type(raw["wires"]) is not dict:
            raise ValueError("invalid node or wires")
        wires = {port: decode_source(source, schema=schema) for port, source in raw["wires"].items()}
        if module:
            if resolve is None:
                raise ValueError("module instances require semantic document v3")
            nodes.append(ModuleNode(raw["id"], resolve(_module_ref(raw["module"])), wires))
        else:
            box = raw["box"]
            _keys(box, ("id", "inputs", "term"))
            ports = _sorts(box["inputs"], schema)
            nodes.append(Node(raw["id"], Box(box["id"], ports, _decode(box["term"], ports, schema)), wires))
    return nodes


def decode_definitions(definitions):
    """Validate a portable registry in any input order, resolving each body once."""
    if type(definitions) is not list or len(definitions) > MAX_DEFINITIONS:
        raise ValueError(f"module registry must contain up to {MAX_DEFINITIONS} definitions")
    indexed = {}
    for raw in definitions:
        checkpoint()
        _keys(raw, ("id", "version", "sha256", "inputs", "nodes", "outputs"))
        ref = ModuleRef(raw["id"], raw["version"], raw["sha256"])
        if ref.key in indexed:
            raise ValueError(f"duplicate module definition: {ref.id}@{ref.version}")
        if definition_digest(raw) != ref.sha256:
            raise ValueError(f"module definition digest mismatch: {ref.id}@{ref.version}")
        indexed[ref.key] = (ref, raw)

    compiled = {}
    active = set()

    def resolve(ref):
        key = ref.key
        if key in active:
            raise ValueError(f"cyclic module dependency: {ref.id}@{ref.version}")
        if key not in indexed:
            raise ValueError(f"unknown module definition: {ref.id}@{ref.version}")
        expected, raw = indexed[key]
        if ref != expected:
            raise ValueError(f"stale module definition pin: {ref.id}@{ref.version}")
        if key in compiled:
            return compiled[key]
        if len(active) > MAX_MODULE_DEPTH:
            raise ValueError("module registry exceeds the definition depth budget")
        active.add(key)
        try:
            inputs = _sorts(raw["inputs"], CURRENT_SCHEMA)
            declared = raw["outputs"]
            if type(declared) is not dict or not declared:
                raise ValueError("module definition needs named outputs")
            outputs = {}
            output_sorts = {}
            for name, port in declared.items():
                _keys(port, ("sort", "source"))
                outputs[name] = decode_source(port["source"])
                output_sorts[name] = decode_sort(port["sort"])
            nodes = _decode_nodes(raw["nodes"], CURRENT_SCHEMA, resolve)
            body = Diagram(inputs, nodes, outputs, schema=CURRENT_SCHEMA)
            if body.output_sort != output_sorts:
                raise TypeError(f"module {ref.id}@{ref.version} output sort does not match its source")
            definition = ModuleDefinition(ref, body)
            compiled[key] = definition
            return definition
        finally:
            active.remove(key)

    for key in sorted(indexed):
        resolve(indexed[key][0])
    return compiled


def decode(data):
    if type(data) is not dict:
        raise ValueError("expected a semantic document object")
    schema = data.get("schema")
    if type(schema) is not int or schema not in _ENCODINGS or data.get("primitive_set") != _ENCODINGS[schema]:
        raise ValueError("unsupported semantic document version")
    keys = ("schema", "primitive_set", "inputs", "nodes", "output")
    _keys(data, (*keys, "definitions") if schema == CURRENT_SCHEMA else keys)
    inputs = _sorts(data["inputs"], schema)
    output = data["output"]
    if schema != CURRENT_SCHEMA:
        if type(output) is not str and (schema == SCHEMA or type(output) is not dict):
            raise ValueError("invalid output")
        return Diagram(inputs, _decode_nodes(data["nodes"], schema), output, schema=schema)

    definitions = decode_definitions(data["definitions"])

    def resolve(ref):
        definition = definitions.get(ref.key)
        if definition is None:
            raise ValueError(f"unknown module definition: {ref.id}@{ref.version}")
        if ref != definition.ref:
            raise ValueError(f"stale module definition pin: {ref.id}@{ref.version}")
        return definition

    if type(output) is dict and set(output) == {"single"}:
        source = decode_source(output["single"])
    elif type(output) is dict and set(output) == {"named"} and type(output["named"]) is dict:
        source = {name: decode_source(value) for name, value in output["named"].items()}
    else:
        raise ValueError("v3 output must specify a single or named source")
    return Diagram(inputs, _decode_nodes(data["nodes"], schema, resolve), source,
                   schema=schema, definitions=definitions)


def dumps(diagram):
    return _canonical(encode(diagram))


def _no_duplicate(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate document key")
        result[name] = value
    return result


def _reject_constant(value):
    raise ValueError(f"unsupported JSON constant: {value}")


def loads(text):
    if type(text) is not str or len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("invalid document size")
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicate, parse_constant=_reject_constant)
    except RecursionError as exc:
        raise ValueError("document exceeds JSON nesting limit") from exc
    return decode(data)


def semantic_hash(diagram):
    """Identify the versioned bytes, not the extensional equality of a morphism."""
    return sha256(dumps(diagram).encode("utf-8")).hexdigest()


def migrate(diagram, *, schema=None):
    """Opt into a newer encoding without changing the existing typed graph."""
    if schema is None:
        schema = max(diagram.schema, STRUCTURED_SCHEMA)
    if type(schema) is not int or schema not in _ENCODINGS or diagram.schema > schema:
        raise ValueError("migration requires the current or a newer semantic schema")
    if diagram.schema == schema:
        return diagram
    return Diagram(diagram.inputs, diagram.nodes, diagram.output, schema=schema)


def catalog():
    """Return the palette of concrete signatures and their exact contracts."""
    atomics = (Q, NAT, INT, POS, ODD, BOOL, CARRY, TRACE)
    sequences = tuple(Sequence(sort) for sort in (Q, NAT, INT, POS, ODD, BOOL))
    common_pairs = tuple(Product(left, right) for left, right in (
        (Q, Q), (NAT, NAT), (INT, INT), (INT, NAT), (INT, POS), (ODD, POS),
    ))
    generic = [resolve_primitive("identity", (sort,)) for sort in (*atomics, *sequences, *common_pairs)]
    for pair in common_pairs:
        generic.extend((resolve_primitive("pair", (pair.left, pair.right)),
                        resolve_primitive("first", (pair,)), resolve_primitive("second", (pair,))))
    for sequence in sequences:
        generic.extend((resolve_primitive("seq_length", (sequence,)),
                        resolve_primitive("seq_slice", (sequence, NAT, NAT)),
                        resolve_primitive("seq_concat", (sequence, sequence))))
    result = []
    for contract in (*PRIMITIVES.values(), *generic):
        inputs = [encode_sort(sort) for sort in contract.inputs]
        key = contract.id + ":" + json.dumps(inputs, sort_keys=True, separators=(",", ":"))
        result.append({
            "id": contract.id, "key": key, "label": contract.label,
            "category": contract.category, "output": encode_sort(contract.output),
            "inputs": [{"name": name, "sort": sort} for name, sort in zip(contract.ports, inputs)],
            "description": contract.law, "law": contract.law, "domain": contract.domain,
            "effects": list(contract.effects), "conversion": contract.conversion,
            "counterexamples": list(contract.counterexamples),
            "schema": SCHEMA if contract.id in V1_IDS else STRUCTURED_SCHEMA,
        })
    return result
