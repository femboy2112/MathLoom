"""Canonical typed diagrams. The bootstrap v1 encoding remains stable."""

from collections.abc import Mapping
from fractions import Fraction
from hashlib import sha256
import json

from .graph import Diagram, Node
from .infer import Box, MAX_LITERAL_DIGITS, MAX_TERM_DEPTH, Term
from .primitives import PRIMITIVES, V1_IDS, resolve_primitive
from .sorts import ATOMIC_SORTS, BOOL, CARRY, INT, NAT, ODD, POS, Q, TRACE, V1_SORTS, Product, Sequence

SCHEMA = 1
PRIMITIVE_SET = "mathloom.core.v0"
CURRENT_SCHEMA = 2
CURRENT_PRIMITIVE_SET = "mathloom.core.v1"
SORTS = V1_SORTS
_ENCODINGS = {SCHEMA: PRIMITIVE_SET, CURRENT_SCHEMA: CURRENT_PRIMITIVE_SET}
_INTEGER_SORTS = frozenset((NAT, INT, POS, ODD))
MAX_BYTES = 1_000_000
MAX_DEPTH = MAX_TERM_DEPTH
MAX_SORT_DEPTH = 16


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
    elif schema == CURRENT_SCHEMA and type(value) is dict:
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
        elif schema == CURRENT_SCHEMA and (sort in _INTEGER_SORTS or sort == BOOL):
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


def encode(diagram):
    return {
        "schema": diagram.schema,
        "primitive_set": _ENCODINGS[diagram.schema],
        "inputs": _encode_ports(diagram.inputs),
        "nodes": [{"id": node.name,
                   "box": {"id": node.box.id, "inputs": _encode_ports(node.box.inputs),
                           "term": encode_term(node.box.term)},
                   "wires": dict(node.wires)} for node in diagram.nodes],
        "output": dict(diagram.output) if isinstance(diagram.output, Mapping) else diagram.output,
    }


def decode(data):
    _keys(data, ("schema", "primitive_set", "inputs", "nodes", "output"))
    schema = data["schema"]
    if type(schema) is not int or schema not in _ENCODINGS or data["primitive_set"] != _ENCODINGS[schema]:
        raise ValueError("unsupported semantic document version")
    inputs = _sorts(data["inputs"], schema)
    output = data["output"]
    if type(data["nodes"]) is not list or (type(output) is not str and
                                          (schema != CURRENT_SCHEMA or type(output) is not dict)):
        raise ValueError("invalid nodes/output")

    nodes = []
    for node in data["nodes"]:
        _keys(node, ("id", "box", "wires"))
        if (type(node["id"]) is not str or type(node["wires"]) is not dict
                or any(type(port) is not str or type(source) is not str
                       for port, source in node["wires"].items())):
            raise ValueError("invalid node or wires")
        box = node["box"]
        _keys(box, ("id", "inputs", "term"))
        if type(box["id"]) is not str or not box["id"]:
            raise ValueError("invalid box ID")
        ports = _sorts(box["inputs"], schema)
        nodes.append(Node(node["id"], Box(box["id"], ports, _decode(box["term"], ports, schema)),
                          node["wires"]))
    return Diagram(inputs, nodes, output, schema=schema)


def dumps(diagram):
    return json.dumps(encode(diagram), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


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


def migrate(diagram):
    """Create a v2 diagram with the same typed graph, execution, and result shape."""
    if diagram.schema == CURRENT_SCHEMA:
        return diagram
    return Diagram(diagram.inputs, diagram.nodes, diagram.output, schema=CURRENT_SCHEMA)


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
            "schema": SCHEMA if contract.id in V1_IDS else CURRENT_SCHEMA,
        })
    return result
