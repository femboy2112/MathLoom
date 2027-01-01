"""Check and run canonical Mathloom documents locally."""

import argparse
from collections.abc import Mapping
from fractions import Fraction
import json
from pathlib import Path
import re

from .document import encode_sort, loads, semantic_hash
from .sorts import CARRY, INT, NAT, ODD, POS, Q, TRACE, Product, Sequence, Trace


_INTEGER = re.compile(r"[+-]?[0-9]+")


def _output(value):
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, Trace):
        return {"states": value.states, "carries": value.carries}
    if isinstance(value, tuple):
        return [_output(item) for item in value]
    if isinstance(value, dict):
        return {name: _output(item) for name, item in value.items()}
    return value


def _convert(sort, value, *, schema):
    if isinstance(sort, Product):
        if type(value) is not list or len(value) != 2:
            raise ValueError("product inputs need an array of two components")
        return (_convert(sort.left, value[0], schema=schema),
                _convert(sort.right, value[1], schema=schema))
    if isinstance(sort, Sequence):
        if type(value) is not list:
            raise ValueError("sequence inputs need an array")
        return tuple(_convert(sort.element, item, schema=schema) for item in value)
    if sort == CARRY and type(value) is list:
        return tuple(_convert(POS, item, schema=schema) for item in value)
    if sort == Q and type(value) in (int, str):
        return Fraction(value)
    if schema >= 2 and sort in (INT, NAT, ODD, POS):
        if type(value) is str and _INTEGER.fullmatch(value):
            return int(value)
    if sort == TRACE:
        if schema == 1:
            raise ValueError("trace source input not supported by this CLI for v1")
        if type(value) is not dict or set(value) != {"states", "carries"}:
            raise ValueError("trace inputs need an object containing states and carries")
        return Trace(_convert(Sequence(ODD), value["states"], schema=schema),
                     _convert(Sequence(POS), value["carries"], schema=schema))
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "run"))
    parser.add_argument("document", type=Path)
    parser.add_argument("--inputs", default="{}", help="JSON named input object. Rational strings allow exact fractions.")
    args = parser.parse_args()
    try:
        diagram = loads(args.document.read_text(encoding="utf-8"))
        if args.command == "check":
            output = diagram.output_sort
            if isinstance(output, Mapping):
                output = {name: encode_sort(sort) for name, sort in output.items()}
            else:
                output = encode_sort(output)
            result = {"semantic_hash": semantic_hash(diagram),
                      "inputs": {name: encode_sort(sort) for name, sort in diagram.inputs.items()},
                      "output": output, "nodes": len(diagram.nodes)}
        else:
            raw = json.loads(args.inputs)
            if type(raw) is not dict or set(raw) != set(diagram.inputs):
                raise ValueError("input keys must match diagram ports")
            inputs = {name: _convert(diagram.inputs[name], value, schema=diagram.schema)
                      for name, value in raw.items()}
            result = {"result": _output(diagram.execute(inputs))}
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, ArithmeticError, OSError) as exc:
        parser.exit(2, f"Mathloom: {exc}\n")


if __name__ == "__main__":
    main()
