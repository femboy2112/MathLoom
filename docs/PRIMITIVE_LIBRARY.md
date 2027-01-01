# Standard library bootstrap

Analogy: libc offers small dependable runtime building blocks; mathlib offers
definitions, algebraic structures, laws and theorems. Mathloom should join these
without treating implementation details or empirical behavior as laws.

## Contract records

Every primitive includes:
- identity/version; display name; input and output object schemas and role;
- precise mathematical semantics and domain/effect discipline;
- evaluator bindings, canonical representation and numerical policy;
- properties scoped to objects and hypotheses, not global tags;
- guard/transfer rules, evidence or proof IDs and versioned dependencies;
- witnesses, counterexamples, executable fixtures and resource expectations.

Example: rational multiplication is total on Q×Q, commutative, associative
under suitable typed regrouping, bilinear in its two variables, and not linear
as a joint map Q²→Q. Both the argument positions and the vector-space structure
matter. A hypothetical blanket "linear" flag is unsound.

The FIRST THREAD registry separates immutable contracts in
`mathloom/primitives.py` from their evaluator bindings in `mathloom/core.py`.
Concrete signatures carry the port labels, mathematical definition, domain
condition, effects, and available counterexamples. The palette uses those same
records, including explicit conversions. Generic operations resolve a specific
argument signature before evaluation.

## Executable library

V2 includes 36 fixed primitive IDs and seven parameterized IDs. The local
palette offers 92 concrete signatures. V1 continues to resolve its original
13 operations.

| Area | Implemented operations and semantics |
|---|---|
| Structure | Typed identity, pair, first, second. Projections carry information-loss metadata |
| Naturals and integers | Exact arithmetic, partial predecessor, Euclidean quotient and remainder, explicit inclusions |
| Rationals | Exact arithmetic, reciprocal, construction from numerator and positive denominator, canonical numerator and denominator |
| Sequences | Length, half-open slice, concatenation, and exact additive folds for Nat, Int, and Q |
| Carry and Collatz | Checked replay, generation and one step, state and carry projection, signal slice and concatenation, explicit conversion of positive exponents to and from the carry role |

`int_divmod` uses `a=bq+r` and `0≤r<|b|`, including for a negative divisor.
Carry concatenation joins signals in order. Seed-dependent replay validates the
resulting prefix as a separate operation. The typed `CarrySeq` role remains
visible across those operations.

## WEFT graph-backed library

WEFT adds a graph-backed standard box **Apply 2D matrix**. It uses a
two-row product of rational pairs and a two-coordinate rational vector.
Two distinct instances of **dot_2d** compute the horizontal and vertical
components in the standard Cartesian coordinates. Typed projections and named
ports make row order and dimensions explicit. Its portable bundle includes
the one shared dot-product definition. The workbench example computes the
change in squared length at the selected point and watches whether it is zero.
A rotation, shear and zero matrix exercise the exact outputs and the finite
scope of this observation.

## Later library families

Planned primitives and constructions, not implementation claims:

| Namespace | Candidates | Structural metadata / conditions |
|---|---|---|
| core.object | identity, constant, pair, project, swap, diagonal, delete | product/cartesian context |
| core.sum | inject, case, tagged error | coproduct or result type |
| core.function | compose, curry, apply, partial-apply | exponential/closed context, explicit argument binding |
| number.nat | zero, successor, comparison, add, multiply, predecessor | predecessor total with saturation or partial by declared contract |
| number.int | sign, gcd, lcm, quotient/remainder, divisibility | quotient convention, nonzero divisor, normalization |
| number.rat | normalize, invert, exact division, power | denominator/nonzero/exponent conditions |
| number.mod | residues, reduction, lift, modular inverse | modulus, representative choice, unit test |
| algebra | ring operation, additive/multiplicative identity, inverse, polynomial evaluation | ring/field/group typeclasses |
| linear | vector, matrix, transpose, matmul, solve, determinant, rank, trace | dimensions, scalar ring, invertibility |
| sequence | index, slice, map, scan, fold, zip, concat | index bounds, sequence length, associativity for parallel fold |
| signal | shift, convolution, FFT/DFT, inverse transform, decimate, window | basis, boundary, normalization, finite/infinite scope |
| analysis | limit, derivative, integral, series | existence conditions, exact vs approximate output |
| dynamics | step, iterate, state machine, delay, fixed-point | stopping policy, guarded feedback, convergence obligations |
| logic | equality, conjunction, disjunction, implication, quantify | proposition/proof distinction |
| probability | distribution, pushforward, marginal, condition | normalization, measurable structure, positive conditioning mass |
| numbertheory | valuation, digit/carry, primality, congruence, CRT | valuation at zero, bases, coprimality |
| collatz | accelerated step, trace, replay, projection, segment composition | positive odd seed, checked carry and window |

These families can extend the same exact contract registry as their type and
evidence requirements become concrete.

## Evidence requirements

- Formal definition alone suffices to state a claim, not to certify every law.
- An authored property needs a proof/derived certificate or must remain assumed.
- A concrete counterexample can refute a universal claim on its stated domain.
- Finite sampling can suggest a property but cannot establish a general one.
- Backend conformance tests address implementation, not completeness of mathematics.
- Keep domain obligations through rewriting and normalization; cancellation may not
  restore undefined points.

## Versioning

Immutable versions of semantic definitions, extensible evaluator bindings and
proof artifacts. Every graph records the version of its semantic dependencies.
User-authored definitions join a local/workspace registry before any promotion.
A new evaluator must pass conformance and scope checks; a changed meaning requires
a new semantic version.
