"""Typed expressions, exact evaluation, and conservative composition analysis."""

import ast
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType

from .budget import checkpoint as check_budget
from .core import check_value
from .execution import TRACE_CALLS, instrument, term_source
from .primitives import resolve_primitive
from .sorts import BOOL, INT, NAT, ODD, POS, Q, Sort, known, valid


MAX_TERM_DEPTH = 64
MAX_LITERAL_DIGITS = 1000


@dataclass(frozen=True)
class Term:
    sort: Sort
    kind: str
    value: object
    args: tuple = ()


_INTEGER_LITERALS = {"nat": NAT, "integer": INT, "positive": POS, "odd": ODD}


def parse(source, inputs):
    if not isinstance(source, str) or len(source) > 4000:
        raise ValueError("invalid expression or expression too long")
    try:
        root = ast.parse(source, mode="eval").body
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("invalid expression syntax") from exc
    binary = {ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul", ast.Div: "div"}

    def call(name, args):
        primitive = resolve_primitive(name, (arg.sort for arg in args))
        return Term(primitive.output, "call", name, args)

    def literal(name, arg):
        sign = 1
        if isinstance(arg, ast.UnaryOp) and isinstance(arg.op, ast.USub):
            arg, sign = arg.operand, -1
        sort = _INTEGER_LITERALS[name]
        if not isinstance(arg, ast.Constant) or type(arg.value) is not int:
            raise ValueError(f"{name} requires one integer literal")
        number = sign * arg.value
        if len(str(number)) > MAX_LITERAL_DIGITS:
            raise ValueError("integer literal exceeds the document digit limit")
        if not valid(sort, number):
            raise ValueError(f"{number} does not belong to {sort}")
        return Term(sort, "constant", number)

    def walk(node, depth=0):
        if depth > MAX_TERM_DEPTH:
            raise ValueError("expression is too deep")
        if isinstance(node, ast.Constant):
            if type(node.value) is int:
                if len(str(node.value)) > MAX_LITERAL_DIGITS:
                    raise ValueError("integer literal exceeds the document digit limit")
                return Term(Q, "constant", Fraction(node.value))
            if type(node.value) is bool:
                return Term(BOOL, "constant", node.value)
        if isinstance(node, ast.Name) and node.id in inputs:
            return Term(inputs[node.id], "input", node.id)
        if isinstance(node, ast.BinOp) and type(node.op) in binary:
            return call(binary[type(node.op)], (walk(node.left, depth+1), walk(node.right, depth+1)))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return call("neg", (walk(node.operand, depth+1),))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name = node.func.id
            if name in _INTEGER_LITERALS:
                if len(node.args) != 1:
                    raise ValueError(f"{name} requires one integer literal")
                return literal(name, node.args[0])
            return call(name, tuple(walk(arg, depth+1) for arg in node.args))
        raise ValueError(f"unsupported syntax: {type(node).__name__}")

    return walk(root)


def _validate_term(term, inputs, depth=0):
    if depth > MAX_TERM_DEPTH or not isinstance(term, Term) or type(term.args) is not tuple:
        raise ValueError("invalid or too-deep term")
    if term.kind == "constant":
        if (term.args or term.sort not in (Q, NAT, INT, POS, ODD, BOOL)
                or not valid(term.sort, term.value)):
            raise ValueError("invalid typed constant")
        return
    if term.kind == "input":
        if term.args or term.value not in inputs or inputs[term.value] != term.sort:
            raise ValueError("input sort mismatch")
        return
    if term.kind != "call":
        raise ValueError("unknown term kind")
    for arg in term.args:
        _validate_term(arg, inputs, depth+1)
    primitive = resolve_primitive(term.value, (arg.sort for arg in term.args))
    if primitive.output != term.sort:
        raise ValueError("primitive output sort mismatch")


def evaluate(term, values, *, on_trace_event=None, checkpoint=None, on_scope_closed=None,
             source_path=None, _term_path=()):
    check_budget()
    if checkpoint is not None and checkpoint is not check_budget:
        checkpoint()
    if term.kind == "constant":
        check_value(term.value)
        return term.value
    if term.kind == "input":
        value = values[term.value]
        check_value(value)
        if not valid(term.sort, value):
            raise TypeError(f"{term.value}: expected {term.sort}")
        return value
    primitive = resolve_primitive(term.value, (arg.sort for arg in term.args))
    args = tuple(evaluate(arg, values, checkpoint=checkpoint,
                          on_trace_event=on_trace_event if source_path is not None else None,
                          on_scope_closed=on_scope_closed, source_path=source_path,
                          _term_path=(*_term_path, index))
                 for index, arg in enumerate(term.args))
    emit = on_trace_event
    if source_path is not None:
        location = term_source(source_path, _term_path)
        if on_trace_event is not None:
            def emit(kind, value, index):
                on_trace_event(location, kind, value, index)
    with instrument(on_trace_event=emit, checkpoint=checkpoint):
        result = primitive.run(*args)
    if (on_scope_closed is not None and source_path is not None and _term_path
            and primitive.id in TRACE_CALLS):
        on_scope_closed("source", location)
    return result


# Sparse polynomials in a fixed ordering of the rational variables.
MAX_TERMS = 512
MAX_DEGREE = 128
MAX_COEFFICIENT_BITS = 4096


class _NormalizationLimit(Exception):
    pass


def _bounded_coefficient(value):
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_COEFFICIENT_BITS:
        raise _NormalizationLimit
    return value


def _clean(poly):
    result = {monomial: value for monomial, value in poly.items() if value}
    if len(result) > MAX_TERMS:
        raise _NormalizationLimit
    for value in result.values():
        _bounded_coefficient(value)
    return result


def _add(left, right, sign=1):
    check_budget(work=len(left)+len(right)+1)
    result = dict(left)
    for monomial, coefficient in right.items():
        result[monomial] = result.get(monomial, Fraction(0)) + sign*coefficient
    return _clean(result)


def _mul(left, right):
    work = len(left)*len(right)
    if work > 20_000 or (left and right
                          and max(map(sum, left)) + max(map(sum, right)) > MAX_DEGREE):
        raise _NormalizationLimit
    check_budget(work=work+1)
    result = {}
    for a, x in left.items():
        for b, y in right.items():
            monomial = tuple(i+j for i, j in zip(a, b))
            result[monomial] = _bounded_coefficient(result.get(monomial, Fraction(0)) + x*y)
            if len(result) > MAX_TERMS:
                raise _NormalizationLimit
    return _clean(result)


@dataclass(frozen=True)
class _RationalForm:
    numerator: dict
    denominator: dict


@dataclass(frozen=True)
class _ProductForm:
    first: object
    second: object


@dataclass(frozen=True)
class Analysis:
    sort: Sort
    obligations: tuple[str, ...]
    polynomial: dict | None
    degree: int | None
    affine: str
    linear: str
    constant: str
    dependencies: tuple[str, ...] | None
    rationale: str
    conditional_polynomial: dict | None
    domain_status: str
    variables: tuple[str, ...]
    fixed_inputs: dict


class _Analyzer:
    def __init__(self, inputs, fixed_inputs=None):
        self.fixed_inputs = {} if fixed_inputs is None else dict(fixed_inputs)
        if not set(self.fixed_inputs) <= set(inputs):
            raise ValueError("fixed analysis inputs must be declared inputs")
        for name, value in self.fixed_inputs.items():
            check_value(value)
            if not valid(inputs[name], value):
                raise TypeError(f"fixed analysis input {name}: expected {inputs[name]}")
        free = {name: sort for name, sort in inputs.items() if name not in self.fixed_inputs}
        self.names = tuple(name for name, sort in free.items() if sort == Q)
        self.all_rational = len(self.names) == len(free)
        self.zero = (0,) * len(self.names)
        self.one = {self.zero: Fraction(1)}
        self.values = {
            name: _RationalForm({tuple(int(i == j) for i in range(len(self.names))): Fraction(1)},
                                self.one)
            for j, name in enumerate(self.names)
        }
        for name, value in self.fixed_inputs.items():
            if inputs[name] == Q:
                self.values[name] = self._constant(value)
        self.obligations = []
        self.unsatisfiable = False

    def _constant(self, value):
        try:
            return _RationalForm(_clean({self.zero: Fraction(value)}), self.one)
        except _NormalizationLimit:
            return None

    def _normalize(self, numerator, denominator):
        """Find an exact polynomial quotient within this bounded fragment."""
        if denominator == self.one:
            return _RationalForm(numerator, denominator)
        if len(denominator) == 1 and self.zero in denominator:
            factor = denominator[self.zero]
            return _RationalForm(_clean({m: c/factor for m, c in numerator.items()}), self.one)
        lead = max(denominator)
        remaining = numerator
        quotient = {}
        steps = 0
        while remaining:
            steps += 1
            if steps > MAX_TERMS:
                raise _NormalizationLimit
            top = max(remaining)
            exponent = tuple(a-b for a, b in zip(top, lead))
            if min(exponent, default=0) < 0:
                return _RationalForm(numerator, denominator)
            coefficient = remaining[top]/denominator[lead]
            quotient[exponent] = coefficient
            remaining = _add(remaining, _mul({exponent: coefficient}, denominator), -1)
        return _RationalForm(_clean(quotient), self.one)

    def _divide(self, numerator, divisor, location):
        if divisor is not None and not divisor.numerator:
            self.unsatisfiable = True
            self.obligations.append(f"{location}: unsatisfiable: denominator identically zero")
            return None
        if divisor is None or set(divisor.numerator) != {self.zero}:
            self.obligations.append(f"{location}: denominator nonzero")
        if numerator is None or divisor is None:
            return None
        return self._normalize(_mul(numerator.numerator, divisor.denominator),
                               _mul(numerator.denominator, divisor.numerator))

    def expression(self, term, values, location):
        check_budget()
        if term.kind == "constant":
            return self._constant(term.value) if term.sort == Q else None
        if term.kind == "input":
            return values.get(term.value)
        primitive = resolve_primitive(term.value, (arg.sort for arg in term.args))
        arguments = [self.expression(arg, values, f"{location}.args.{index}")
                     for index, arg in enumerate(term.args)]
        transfer = primitive.transfer
        try:
            if transfer == "div":
                return self._divide(*arguments, f"{location}.args.1")
            if transfer == "recip":
                return self._divide(_RationalForm(self.one, self.one), arguments[0],
                                    f"{location}.args.0")
            if primitive.domain != "total":
                self.obligations.append(f"{location}: {primitive.id}: {primitive.domain}")
            if transfer == "id":
                return arguments[0]
            if transfer == "pair":
                return _ProductForm(*arguments)
            if transfer in ("first", "second") and isinstance(arguments[0], _ProductForm):
                return getattr(arguments[0], transfer)
            if not all(isinstance(arg, _RationalForm) for arg in arguments):
                return None
            if transfer == "neg":
                value = arguments[0]
                return _RationalForm({m: -c for m, c in value.numerator.items()}, value.denominator)
            if transfer in ("add", "sub", "mul"):
                a, b = arguments
                denominator = _mul(a.denominator, b.denominator)
                if transfer == "mul":
                    numerator = _mul(a.numerator, b.numerator)
                else:
                    numerator = _add(_mul(a.numerator, b.denominator),
                                     _mul(b.numerator, a.denominator),
                                     1 if transfer == "add" else -1)
                return self._normalize(numerator, denominator)
        except _NormalizationLimit:
            return None
        return None

    def report(self, sort, value):
        obligations = tuple(self.obligations)
        domain = "empty-domain" if self.unsatisfiable else "conditional" if obligations else "total"
        polynomial = (value.numerator
                      if isinstance(value, _RationalForm) and value.denominator == self.one else None)
        if polynomial is None or obligations or sort != Q or not self.all_rational:
            conditional = polynomial if obligations and not self.unsatisfiable else None
            rationale = "No full-domain polynomial certificate. Original obligations remain in force."
            if conditional is not None:
                rationale = "exact polynomial value only where the original obligations hold"
            return Analysis(sort, obligations, None, None, "unknown", "unknown", "unknown", None,
                            rationale, conditional, domain, self.names, dict(self.fixed_inputs))
        degree = max((sum(monomial) for monomial in polynomial), default=0)
        dependencies = tuple(name for i, name in enumerate(self.names)
                             if any(monomial[i] > 0 for monomial in polynomial))

        def judgment(condition):
            return "proved" if condition else "refuted"

        return Analysis(sort, (), polynomial, degree, judgment(degree <= 1),
                        judgment(degree <= 1 and polynomial.get(self.zero, 0) == 0),
                        judgment(degree == 0), dependencies,
                        "Exact sparse polynomial normalization over Q with zero polynomial degree 0.",
                        None, domain, self.names, dict(self.fixed_inputs))


def characterize(term, inputs):
    analyzer = _Analyzer(inputs)
    value = analyzer.expression(term, analyzer.values, "term")
    return analyzer.report(term.sort, value)


def analyze_diagram(diagram, *, fixed_inputs=None):
    """Compose bound terms by instance, preserving every scheduled obligation."""
    from collections.abc import Mapping
    from .graph import ModuleNode, PortRef

    analyzer = _Analyzer(diagram.inputs, fixed_inputs)

    def compose(body, inputs, path):
        values = dict(inputs)
        for node in body.nodes:
            check_budget()
            location = (*path, node.name)
            bindings = {name: values.get(source) for name, source in node.wires.items()}
            if isinstance(node, ModuleNode):
                outputs = compose(node.module.body, bindings, location)
                values.update({PortRef(node.name, port): value for port, value in outputs.items()})
            else:
                values[node.name] = analyzer.expression(node.box.term, bindings, "/".join(location))
        if isinstance(body.output, Mapping):
            return {name: values.get(source) for name, source in body.output.items()}
        return values.get(body.output)

    output = compose(diagram, analyzer.values, ())
    if isinstance(diagram.output, Mapping):
        return {name: analyzer.report(diagram.output_sort[name], value) for name, value in output.items()}
    return analyzer.report(diagram.output_sort, output)


@dataclass(frozen=True)
class Box:
    id: str
    inputs: dict
    term: Term

    def __post_init__(self):
        if type(self.id) is not str or not self.id:
            raise ValueError("invalid box ID")
        try:
            self.id.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("box ID must be valid Unicode text") from exc
        if not all(isinstance(name, str) and name.isidentifier() and known(sort)
                   for name, sort in self.inputs.items()):
            raise ValueError("invalid box input declarations")
        object.__setattr__(self, "inputs", MappingProxyType(dict(self.inputs)))
        _validate_term(self.term, self.inputs)

    def run(self, **values):
        return self.execute(values)

    def execute(self, values, *, on_trace_event=None, checkpoint=None,
                on_scope_closed=None, source_path=None):
        if set(values) != set(self.inputs):
            raise TypeError("box input contract violated")
        for name, sort in self.inputs.items():
            check_value(values[name])
            if not valid(sort, values[name]):
                raise TypeError(f"box input {name}: expected {sort}")
        return evaluate(self.term, values, on_trace_event=on_trace_event, checkpoint=checkpoint,
                        on_scope_closed=on_scope_closed, source_path=source_path)

    @property
    def output(self):
        return self.term.sort

    def analyze(self):
        return characterize(self.term, self.inputs)


def compile_box(id, inputs, source):
    return Box(id, inputs, parse(source, inputs))
