# Standard library bootstrap

Analogy: libc offers small dependable runtime building blocks; mathlib offers
definitions, algebraic structures, laws and theorems. Mathloom should join these
without treating implementation details or empirical behavior as laws.

## Native contract record (proposed)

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

## Seed library roadmap

Implemented in the prototype (13): rational id/add/sub/mul/neg/div/abs,
explicit natural/positive-odd inclusion into Q, Collatz trace/replay/result/carries.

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

The first vertical slice should implement core.object, number.nat/int/rat, sequence,
and collatz before speculative category machinery or advanced transforms.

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
