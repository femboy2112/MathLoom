"""Small, exact semantic kernel. No eval, implicit coercions, or proof-by-testing."""
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

Q, NAT, ODD, CARRY, TRACE = "Q", "Nat", "OddPositive", "CarrySeq", "CollatzTrace"

@dataclass(frozen=True)
class Trace:
    states: tuple[int, ...]
    carries: tuple[int, ...]

def valid(sort, v):
    if sort == Q:
        return type(v) in (int, Fraction)
    if sort == NAT:
        return type(v) is int and v >= 0
    if sort == ODD:
        return type(v) is int and v > 0 and v % 2 == 1
    if sort == CARRY:
        return type(v) is tuple and all(type(a) is int and a > 0 for a in v)
    if sort == TRACE:
        return (isinstance(v, Trace) and len(v.states) == len(v.carries) + 1
                and all(valid(ODD, n) for n in v.states)
                and valid(CARRY, v.carries)
                and all(3*n+1 == m*(2**a) for n,m,a in
                        zip(v.states, v.states[1:], v.carries)))
    raise ValueError(f"unknown sort {sort}")

def step(n):
    m, a = 3*n+1, 0
    while m % 2 == 0:
        m //= 2
        a += 1
    return m, a

def trace(n, k):
    states, carries = [n], []
    for _ in range(k):
        n, a = step(n)
        states.append(n)
        carries.append(a)
    return Trace(tuple(states), tuple(carries))

def replay(n, carries, k):
    """Evaluate the exact affine convolution, validating each encoded carry."""
    if k > len(carries):
        raise ValueError("window exceeds carry signal")
    seed, states, used = n, [n], []
    # Maintain numerator of (3^j*n + B)/2^S without dropping carry.
    A, B, D = 1, 0, 1
    for a in carries[:k]:
        A, B, D = 3*A, 3*B+D, D*2**a
        numerator = A*seed+B
        if numerator % D or (numerator // D) % 2 != 1:
            raise ValueError("invalid carry for seed/prefix")
        states.append(numerator // D)
        used.append(a)
    return Trace(tuple(states), tuple(used))

@dataclass(frozen=True)
class Primitive:
    id: str
    inputs: tuple[str, ...]
    output: str
    implementation: Callable
    law: str
    domain: str = "total"
    transfer: str = "opaque"

    def run(self, *args):
        if len(args) != len(self.inputs) or not all(valid(t,v) for t,v in zip(self.inputs,args)):
            raise TypeError(f"{self.id}: expected {self.inputs}, got {args}")
        result = self.implementation(*args)
        if not valid(self.output, result):
            raise TypeError(f"{self.id}: invalid output")
        return result

def div(a,b):
    if b == 0:
        raise ValueError("division by zero")
    return Fraction(a)/Fraction(b)

PRIMITIVES = {p.id:p for p in [
    Primitive("id", (Q,), Q, lambda x:x, "id(x)=x", transfer="id"),
    Primitive("add", (Q,Q), Q, lambda x,y:x+y, "(x,y)↦x+y", transfer="add"),
    Primitive("sub", (Q,Q), Q, lambda x,y:x-y, "(x,y)↦x-y", transfer="sub"),
    Primitive("mul", (Q,Q), Q, lambda x,y:x*y, "(x,y)↦xy", transfer="mul"),
    Primitive("neg", (Q,), Q, lambda x:-x, "x↦−x", transfer="neg"),
    Primitive("div", (Q,Q), Q, div, "(x,y)↦x/y", "y != 0", "div"),
    Primitive("abs", (Q,), Q, abs, "x↦|x|"),
    Primitive("nat_to_q", (NAT,), Q, Fraction, "canonical inclusion"),
    Primitive("odd_to_q", (ODD,), Q, Fraction, "canonical inclusion"),
    Primitive("collatz_trace", (ODD,NAT), TRACE, trace, "exact accelerated odd steps"),
    Primitive("collatz_replay", (ODD,CARRY,NAT), TRACE, replay,
              "exact affine carry convolution", "valid carry prefix and window"),
    Primitive("collatz_result", (TRACE,), ODD, lambda t:t.states[-1], "last state"),
    Primitive("collatz_carries", (TRACE,), CARRY, lambda t:t.carries, "carry projection"),
]}
