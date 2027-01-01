# From custom form to characterized morphism

## The central algorithm

Characterization is a vector of judgments, not a single score and not a prediction
that all future forms are decidable. An input specification is part of the theorem.

Given user-provided form F and optional declarations:

1. Parse into a restricted, typed, canonical intermediate language. Distinguish
   executable form, mathematical definition, relation, and opaque reference.
2. Resolve free variables and parameters, infer their types via unification/typeclass
   constraints. Ask for ambiguity resolution rather than assuming a domain.
3. Derive codomain, shape, effects, feature dependencies and domain predicates.
4. Compose property transfer rules over the graph, retaining all prerequisites.
5. Normalize in suitable exact theories: polynomial/rational/algebraic forms,
   modular arithmetic, linear operators, finite relations, etc. Guard rewrites.
6. Generate proof obligations for unresolved prerequisites, equality, totality or
   claimed special structure. Use a small trusted checker when available.
7. Run discriminating counterexample probes: singularities, boundary values,
   parity, dimensional mismatch, zero/identity, alternate representations, holdouts.
   Successful probes remain observations; concrete valid counterexamples refute.
8. Return a property ledger with scope, status, assumptions, witness/certificate,
   provenance and explanation. Freeze a candidate box signature only after type
   constraints are solved or explicitly parameterized.

### Example: rational scalar fragment

- x+y: degree 1, jointly linear Q²→Q.
- x*y: degree 2; multivariate polynomial; bilinear, not jointly linear.
- 3*x+2: degree 1, affine, not linear.
- x*x - x*x + y: exact normalization y; jointly linear, depends only on y.
- x/(3-1): exact normalization x/2, total on Q.
- x/x - x/x: evaluates to zero where defined, but excluding x=0 is mandatory.
  The rational normalizer records the conditional zero polynomial and preserves
  the original denominator obligations.
- abs(x): total on Q by primitive contract. Its polynomial characterization is
  unknown. A separate witness x=1, y=-1 refutes additivity.

The implementation derives polynomial degree, affine, linear, and constant
properties, value dependency, and denominator or primitive obligations. It
propagates through the acyclic graph and checks the complete execution domain,
including disconnected nodes and projected product components. Supported
rational quotients can yield a polynomial certificate on the original domain.
Opaque calls and bounded normalization return explicit unknowns.

`Diagram.analyze(fixed_inputs=...)` records exact bindings and ordered free
variables. For example, `m*x+b` has joint degree two over `(m,x,b)` and degree
one in `x` with fixed nonzero `m` and fixed `b`. The API exposes both scopes
through whole-graph checking and sampled-plot analysis.

## General property schema

A judgment C ⊢ P(f : A→B) has:
- Context C: assumptions/typeclasses, parameter constraints, branch/domain scope.
- P: total, pure, deterministic, linear, affine, k-linear, continuous, measurable,
  monotone, injective, surjective, invertible, group homomorphism, equivariant,
  retains carry, resource bound, etc.
- State: derived certificate; externally checked proof; conditional; refuted with
  witness; observed; unknown. Keep proof assumptions and versions.
- Proof dependencies and representation or coordinate conventions.

Properties can disagree on distinct domains or parameter choices. An affine
map restricted to a positive cone is not automatically a linear map of vector
spaces. Preserve the difference between syntactic dependency, semantic
dependency, and domain dependency.

## Compositional rule examples

- If f and g are total and domains align, g∘f is total.
- If f and g are linear over the same field on compatible vector spaces,
  g∘f is linear. Parallel pairing of linear maps is linear under product structure.
- If f and g are injective, g∘f is injective. Failure of injectivity in g alone
  need not imply failure in g∘f because f may restrict its image.
- If f and g are continuous with compatible topologies, g∘f is continuous.
- If f is partial, g∘f inherits f's domain predicate and pulls g's predicate
  back along f; it may not be simplified away merely by expression cancellation.
- Products, sums and compositions carry different laws in different categories;
  not every operation supports duplication or deletion.

## Test strategy

Positive/negative/unknown cases and mutation controls must coexist. A false
transfer rule such as "products of linear terms are linear" must fail on x*x.
A bad domain-elision rule must fail on x/x - x/x. An invalid carry cannot be
accepted merely because a terminal rational expression happens to be integral.

Fresh holdouts should differ from rule-authoring examples: hidden custom forms,
different normal forms, composed nonlinear cancellations, domain singularities,
alternate matrix dimensions, or non-commutative algebra examples. Track proof
checker acceptance separately from evaluator conformance and experiment results.

## Next verdict-changing experiment

WEFT binds symbolic inputs and named results through pinned subgraphs, in the
same eager order as their evaluator. Inferred obligations retain nested paths,
including obligations of internal nodes that contribute no result. `effect_sites`
exposes separately the declared domain and effects of primitive call sites.

The next experiment should extend certificates beyond the scalar rational
fragment. Begin with exact matrix/vector rules scoped to the declared basis
and dimensions. Use held-out reference proofs and compare false certificates,
unknown coverage, obligation preservation, and cost.

Long-term, Nous may propose new property transfer rules and candidate
equivalences, but rule promotion requires checked derivation or a deliberately
limited trusted extension. A learned heuristic is not a trusted proof rule.
