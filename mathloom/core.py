"""Exact implementations of the trusted primitive contracts."""

from fractions import Fraction
from operator import add, mul, neg, sub
from types import MappingProxyType

from .budget import checkpoint as check_budget
from .budget import checkpoint_items
from .execution import checkpoint, emit_trace
from .primitives import PRIMITIVES, Primitive, resolve_primitive
from .sorts import BOOL, CARRY, INT, NAT, ODD, POS, Q, TRACE, Product, Sequence, Trace, valid


def step(n):
    m = 3 * n + 1
    # The least significant set bit gives the exact power of two in m.
    a = (m & -m).bit_length() - 1
    return m >> a, a

def _emit_transition(previous, state, carry, index):
    emit_trace("state", state, index)
    emit_trace("carry", carry, index)
    emit_trace("transition", (previous, state, carry), index)

def trace(n, k):
    states, carries = [n], []
    emit_trace("state", n, 0)
    for index in range(1, k + 1):
        checkpoint_items(2 * index + 4)
        checkpoint(n)
        previous = n
        n, a = step(n)
        states.append(n)
        carries.append(a)
        _emit_transition(previous, n, a, index)
    return Trace(tuple(states), tuple(carries))

def replay(n, carries, k):
    """Evaluate the exact affine convolution, validating each encoded carry."""
    if k > len(carries):
        raise ValueError("window exceeds carry signal")
    seed, states, used = n, [n], []
    emit_trace("state", n, 0)
    # Maintain numerator of (3^j*n + B)/2^S without dropping carry.
    A, B, D = 1, 0, 1
    for offset in range(k):
        index = offset + 1
        checkpoint_items(2 * index + 4)
        checkpoint(D)
        a, previous = carries[offset], states[-1]
        if a != step(previous)[1]:
            raise ValueError("invalid carry for seed/prefix")
        A, B, D = 3*A, 3*B+D, D << a
        numerator = A*seed+B
        checkpoint(numerator)
        state, remainder = divmod(numerator, D)
        if remainder or state % 2 != 1:
            raise ValueError("invalid carry for seed/prefix")
        states.append(state)
        used.append(a)
        _emit_transition(previous, state, a, index)
    return Trace(tuple(states), tuple(used))


def div(a, b):
    if b == 0:
        raise ValueError("division by zero")
    return Fraction(a) / Fraction(b)


def _predecessor(n):
    if n == 0:
        raise ValueError("zero has no natural predecessor")
    return n - 1


def _quotient_remainder(a, b):
    if b == 0:
        raise ValueError("division by zero")
    quotient, remainder = divmod(a, abs(b))
    return (quotient if b > 0 else -quotient, remainder)


def _slice(sequence, start, stop):
    if not start <= stop <= len(sequence):
        raise ValueError("slice requires start <= stop <= sequence length")
    return sequence[start:stop]


def _sum(sequence):
    total = 0
    for value in sequence:
        total += value
        check_budget(total)
    return total


def _parts(q):
    rational = Fraction(q)
    return rational.numerator, rational.denominator


def _same(value):
    return value


IMPLEMENTATIONS = MappingProxyType({
    "id": _same,
    "identity": _same,
    "pair": lambda a, b: (a, b),
    "first": lambda pair: pair[0],
    "second": lambda pair: pair[1],
    "add": add,
    "sub": sub,
    "mul": mul,
    "neg": neg,
    "div": div,
    "abs": abs,
    "nat_to_q": Fraction,
    "odd_to_q": Fraction,
    "nat_to_int": _same,
    "int_to_q": Fraction,
    "nat_succ": lambda n: n + 1,
    "nat_pred": _predecessor,
    "nat_add": add,
    "nat_mul": mul,
    "int_add": add,
    "int_sub": sub,
    "int_mul": mul,
    "int_neg": neg,
    "int_divmod": _quotient_remainder,
    "rat_recip": lambda q: div(1, q),
    "rat_make": Fraction,
    "rat_parts": _parts,
    "seq_length": len,
    "seq_slice": _slice,
    "seq_concat": add,
    "seq_sum_q": _sum,
    "seq_sum_nat": _sum,
    "seq_sum_int": _sum,
    "carry_exponents": _same,
    "carry_from_exponents": _same,
    "carry_slice": _slice,
    "carry_concat": add,
    "collatz_step": step,
    "collatz_trace": trace,
    "collatz_replay": replay,
    "collatz_states": lambda trace: trace.states,
    "collatz_result": lambda trace: trace.states[-1],
    "collatz_carries": lambda trace: trace.carries,
})


def check_value(value):
    """Apply structural budget limits before processing a runtime value."""
    if isinstance(value, Trace):
        check_budget((value.states, value.carries))
    else:
        check_budget(value)


def run_primitive(primitive, *args):
    if len(args) != len(primitive.inputs):
        raise TypeError(f"{primitive.id}: expected {len(primitive.inputs)} inputs")
    for sort, value in zip(primitive.inputs, args):
        check_value(value)
        if not valid(sort, value):
            raise TypeError(f"{primitive.id}: expected {sort}")
    result = IMPLEMENTATIONS[primitive.id](*args)
    check_value(result)
    if not valid(primitive.output, result):
        raise TypeError(f"{primitive.id}: invalid output")
    return result
