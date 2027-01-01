"""Versioned contracts for the trusted primitive library."""

from dataclasses import dataclass
from types import MappingProxyType

from .sorts import CARRY, INT, NAT, ODD, POS, Q, TRACE, Product, Sequence, Sort, known


@dataclass(frozen=True)
class Primitive:
    id: str
    inputs: tuple[Sort, ...]
    output: Sort
    law: str
    label: str
    ports: tuple[str, ...]
    category: str
    domain: str = "total"
    transfer: str = "opaque"
    effects: tuple[str, ...] = ()
    conversion: bool = False
    counterexamples: tuple[str, ...] = ()

    def run(self, *args):
        # Compatibility for callers of the bootstrap registry.
        from .core import run_primitive
        return run_primitive(self, *args)


LOSS = ("information-loss",)
EVENTS = ("trace-events",)


def _primitive(id, label, category, inputs, output, law, **metadata):
    return Primitive(id, tuple(sort for _, sort in inputs), output, law, label,
                     tuple(name for name, _ in inputs), category, **metadata)


def _rat(id, label, inputs, law, **metadata):
    return _primitive(id, label, "Rational numbers", inputs, Q, law, **metadata)


def _conversion(id, label, source, target, law, *, effects=()):
    return _primitive(id, label, "Conversions", (("value", source),), target, law,
                      conversion=True, effects=effects)


V1_PRIMITIVES = (
    _rat("id", "Identity", (("value", Q),), "Returns x.", transfer="id"),
    _rat("add", "Add", (("a", Q), ("b", Q)), "Returns a + b.",
         transfer="add", effects=LOSS),
    _rat("sub", "Subtract", (("a", Q), ("b", Q)), "Returns a − b.",
         transfer="sub", effects=LOSS),
    _rat("mul", "Multiply", (("a", Q), ("b", Q)), "Returns a × b.",
         transfer="mul", effects=LOSS,
         counterexamples=("Doubling both (1, 1) inputs multiplies the result by four, so multiplication is not jointly linear.",)),
    _rat("neg", "Negate", (("value", Q),), "Returns −x.", transfer="neg"),
    _rat("div", "Divide", (("numerator", Q), ("denominator", Q)),
         "Returns the exact rational quotient a/b.", domain="denominator != 0",
         transfer="div", effects=LOSS, counterexamples=("1/0 is undefined.",)),
    _rat("abs", "Absolute value", (("value", Q),), "Returns |x|.", effects=LOSS,
         counterexamples=("At 1 and −1, abs(1 + (−1)) = 0 and abs(1) + abs(−1) = 2.",)),
    _conversion("nat_to_q", "Natural → rational", NAT, Q, "Includes n as n/1."),
    _conversion("odd_to_q", "Positive odd → rational", ODD, Q, "Includes n as n/1."),
    _primitive("collatz_trace", "Generate Collatz trace", "Collatz",
               (("seed", ODD), ("window", NAT)), TRACE,
               "Starts at the seed and generates exactly k accelerated odd steps with their carries.",
               effects=EVENTS),
    _primitive("collatz_replay", "Replay Collatz carries", "Collatz",
               (("seed", ODD), ("carries", CARRY), ("window", NAT)), TRACE,
               "Replays the first k carries using the exact affine convolution, validating every prefix.",
               domain="valid carry prefix and window", effects=EVENTS + LOSS,
               counterexamples=("Seed 7 with carries [2] and window 1 is undefined.",)),
    _primitive("collatz_result", "Last Collatz state", "Collatz",
               (("trace", TRACE),), ODD, "Projects the last odd state.", effects=LOSS),
    _primitive("collatz_carries", "Collatz carries", "Collatz",
               (("trace", TRACE),), CARRY, "Projects the ordered carry exponents.", effects=LOSS),
)

V2_PRIMITIVES = (
    _conversion("nat_to_int", "Natural → integer", NAT, INT, "Includes n as an integer."),
    _conversion("int_to_q", "Integer → rational", INT, Q, "Includes z as z/1."),
    _conversion("carry_exponents", "Carries → positive sequence", CARRY, Sequence(POS),
                "Returns the same exponents as a positive sequence, discarding the carry role.",
                effects=("role-erasure",)),
    _conversion("carry_from_exponents", "Positive sequence → carries", Sequence(POS), CARRY,
                "Interprets the exponents as a carry signal, without seed-dependent validation."),
    _primitive("nat_succ", "Next natural", "Natural numbers", (("value", NAT),), NAT,
               "Returns n + 1."),
    _primitive("nat_pred", "Previous natural", "Natural numbers", (("value", NAT),), NAT,
               "Returns n − 1 when n is positive.", domain="value > 0",
               counterexamples=("Zero has no natural predecessor.",)),
    _primitive("nat_add", "Add naturals", "Natural numbers", (("a", NAT), ("b", NAT)), NAT,
               "Returns a + b.", effects=LOSS),
    _primitive("nat_mul", "Multiply naturals", "Natural numbers", (("a", NAT), ("b", NAT)), NAT,
               "Returns a × b.", effects=LOSS),
    _primitive("int_add", "Add integers", "Integers", (("a", INT), ("b", INT)), INT,
               "Returns a + b.", effects=LOSS),
    _primitive("int_sub", "Subtract integers", "Integers", (("a", INT), ("b", INT)), INT,
               "Returns a − b.", effects=LOSS),
    _primitive("int_mul", "Multiply integers", "Integers", (("a", INT), ("b", INT)), INT,
               "Returns a × b.", effects=LOSS),
    _primitive("int_neg", "Negate integer", "Integers", (("value", INT),), INT,
               "Returns −z."),
    _primitive("int_divmod", "Quotient and remainder", "Integers", (("a", INT), ("b", INT)),
               Product(INT, NAT), "Returns the unique (q, r) with a = bq + r and 0 ≤ r < |b|.",
               domain="divisor != 0", effects=LOSS,
               counterexamples=("For a = −13 and b = −5, the quotient and remainder are (3, 2).",)),
    _rat("rat_recip", "Reciprocal", (("value", Q),), "Returns 1/x.",
         domain="value != 0", transfer="recip", counterexamples=("Reciprocal of 0 is undefined.",)),
    _rat("rat_make", "Make fraction", (("numerator", INT), ("denominator", POS)),
         "Returns the rational n/d in reduced form. Original numerator and denominator are not retained.",
         effects=LOSS),
    _primitive("rat_parts", "Numerator and denominator", "Rational numbers", (("value", Q),),
               Product(INT, POS), "Returns the unique coprime pair (n, d) with d > 0 and x = n/d."),
    _primitive("collatz_step", "One Collatz step", "Collatz", (("seed", ODD),),
               Product(ODD, POS), "Returns the next odd state m and carry a with 3n + 1 = 2ᵃm."),
    _primitive("collatz_states", "Collatz states", "Collatz", (("trace", TRACE),), Sequence(ODD),
               "Projects the ordered states, including the seed, while omitting the explicit carry signal.",
               effects=("carry-omission",)),
    _primitive("carry_slice", "Slice carries", "Collatz",
               (("carries", CARRY), ("start", NAT), ("stop", NAT)), CARRY,
               "Retains the zero-indexed half-open carry interval [start, stop).",
               domain="start <= stop <= length(carries)", effects=LOSS),
    _primitive("carry_concat", "Join carries", "Collatz", (("left", CARRY), ("right", CARRY)),
               CARRY, "Joins two signals in order without validating replay at a seed.", effects=LOSS),
    *(_primitive(id, label, "Sequences", (("sequence", Sequence(sort)),), sort,
                 "Folds exact addition from zero, including the empty sequence.", effects=LOSS)
      for id, label, sort in (("seq_sum_q", "Sum rationals", Q),
                              ("seq_sum_nat", "Sum naturals", NAT),
                              ("seq_sum_int", "Sum integers", INT))),
)

V1_IDS = frozenset(p.id for p in V1_PRIMITIVES)
PRIMITIVES = MappingProxyType({p.id: p for p in (*V1_PRIMITIVES, *V2_PRIMITIVES)})
GENERIC_IDS = frozenset(("identity", "pair", "first", "second", "seq_length", "seq_slice", "seq_concat"))


def resolve_primitive(id, sorts):
    """Resolve a call against a concrete, exactly matching input signature."""
    sorts = tuple(sorts)
    if id in PRIMITIVES:
        primitive = PRIMITIVES[id]
        if primitive.inputs == sorts:
            return primitive
        raise TypeError(f"{id}: expected {primitive.inputs}, got {sorts}")

    if id not in GENERIC_IDS:
        raise ValueError(f"unknown primitive: {id}")
    if not all(known(sort) for sort in sorts):
        raise TypeError(f"{id}: unsupported input sort")
    if id == "identity" and len(sorts) == 1:
        return _primitive(id, "Identity", "Structure", (("value", sorts[0]),),
                          sorts[0], "Returns the same value and sort.", transfer="id")
    if id == "pair" and len(sorts) == 2:
        return _primitive(id, "Make pair", "Structure", (("left", sorts[0]), ("right", sorts[1])),
                          Product(*sorts), "Retains both inputs as an ordered product.", transfer="pair")
    if id in ("first", "second") and len(sorts) == 1 and isinstance(sorts[0], Product):
        sort = sorts[0]
        return _primitive(id, "First of pair" if id == "first" else "Second of pair", "Structure",
                          (("pair", sort),), sort.left if id == "first" else sort.right,
                          "Projects the selected component of an ordered product.",
                          transfer=id, effects=LOSS)
    if sorts and isinstance(sorts[0], Sequence):
        sort = sorts[0]
        if id == "seq_length" and sorts == (sort,):
            return _primitive(id, "Length", "Sequences", (("sequence", sort),), NAT,
                              "Returns the number of sequence entries.", effects=LOSS)
        if id == "seq_slice" and sorts == (sort, NAT, NAT):
            return _primitive(id, "Slice sequence", "Sequences",
                              (("sequence", sort), ("start", NAT), ("stop", NAT)), sort,
                              "Retains the zero-indexed half-open interval [start, stop).",
                              domain="start <= stop <= length(sequence)", effects=LOSS,
                              counterexamples=("For a length-three sequence, stop = 4 is undefined.",))
        if id == "seq_concat" and sorts == (sort, sort):
            return _primitive(id, "Join sequences", "Sequences", (("left", sort), ("right", sort)),
                              sort, "Concatenates both sequences in order.", effects=LOSS)
    raise TypeError(f"{id}: incompatible input sorts {sorts}")
