# MATHLOOM — architecture and execution roadmap

## Purpose and non-goals

Build an original mathematical dataflow workbench. Users construct operations
by wiring boxes, authoring mathematical forms, or enclosing existing diagrams.
The same semantic IR should be inspectable by a human, Nous, a symbolic
rewriter, a proof checker, and alternative execution backends.

The target is not an exact reproduction of a proprietary interface. Nor is
universal automatic theorem discovery an acceptance criterion. General semantic
properties of arbitrary executable programs are not decidable; useful fragments,
conditional certificates, proof obligations and unknown results are the solution.

## Two foundational libraries, one shared semantic contract

1. **libmathloom-core** (libc-inspired): small deterministic runtime ABI,
   canonical object representations, exact scalar arithmetic, structural
   combinators, resource budgets, error/partiality semantics, traces, versioned
   serialization; later native backends. Trusted implementation surface small.
2. **mathloom-math** (mathlib-inspired): objects, typeclasses, morphism
   descriptors, properties, laws, proofs, counterexamples, examples, inference
   transfer rules, mathematical constructions, optional evaluator bindings.
   Many definitions can be symbolic and not computable.
3. **mathloom-ir** is their interface: standalone portable typed expression
   and diagram format; no renderer or kernel pointer embedded in serialized IR.

The executor implements computations. The math library establishes contracts.
Neither a successful execution nor a convenient name proves a mathematical law.
Keep mathematical totality separate from runtime resource exhaustion.

## Semantic IR

A node definition has a permanent ID, versioned signature, parameter variables,
port sorts and roles, mathematical definition, domain/side conditions, output
relations, declared effects, evaluator bindings, property certificates and
provenance. A node instance has stable local ID, chosen bindings, wires and
configuration. Geometry is separate from semantics so moving nodes cannot alter
a calculation.

Port roles (do not conflate):

- Value: mathematical object supplied by the graph.
- Parameter/context: choice affecting the mathematical operator (window, modulus,
  basis). Parameters can be fixed or supplied as explicit values.
- Proof/witness: certificate or evidence required by a refined input contract.
- State: explicit state and time interface for dynamical operations.
- Diagnostic: optional observation, status or trace; cannot silently change data.

A compositional box may denote A→B, A×P→B, an explicitly partial map,
A→Result(B,E), a relation, or a state transition A×S→B×S. Keep domains,
codomains, properties, representations, and execution strategies distinct.

Type objects start with Nat, Int, Rat, Bool, products, sums, finite sequences,
refinements and matrices of known shape. Next support field/ring/ordered algebra
typeclasses, streams, sets/relations, dependent shapes and function objects.
A wire is legal only via exact type compatibility, proven admissible refinement,
or an explicit converter node. Never silently drop precision, units, phase,
dimension, domain information, carry, or provenance.

FIRST THREAD executes the Nat, Int, rational, Boolean, product, and finite
sequence fragment, together with refined positive and odd sorts and distinct
Collatz carry and trace roles. Named graph results can refer to several sources.
Product components use explicit projection nodes. The semantic document format
specifies the supported encodings and v1 migration.

WEFT's v3 document explicitly binds reusable definitions to instances. A versioned
definition contains its local DAG and named port interface. An instance pins
the definition digest and supplies its own external wires. Hierarchical
evaluation visits the caller's schedule in order and executes a module's
entire local schedule at its position. A port reference selects one declared
output. Definition registry order and editor layout have independent roles.

## Category-aware graph compiler

- Composition: connect outputs to matching inputs; preserve semantic side conditions.
- Identity: wire-only identity for each supported object.
- Products: pair/project/duplicate/delete only in a context with cartesian
  structure. A valid fan-out in classical data flow is not a law of every category.
- Monoidal structure: tensor/parallel combination, explicit unit and symmetry
  where the underlying category supplies them.
- Coproducts: tagged alternatives, case analysis, and explicit failure branches.
- Function objects: curry/apply when exponential structure is available.
- Feedback: explicit delay/state or certified fixed-point construction;
  reject unguarded combinational cycles by default.
- Relations: distinguish nondeterministic, stochastic and deterministic arrows.
- Rewriting: semantic equality or declared equivalence in the relevant category,
  never diagram layout similarity alone.

Compilation: resolve definitions → parse IR → solve type/shape constraints →
check refinements and effects → emit domain obligations → derive properties →
schedule/budget execution → record exact provenance and trace.
A mathematically meaningful but non-executable diagram remains inspectable.

## Semantic processor

See SEMANTIC_PROCESSOR.md. Compile the requested property and reference-frame
observers beside the computation, preserve evidence during execution, and
return explicitly scoped judgments on halting. The property-rule graph is
separate from dataflow but refers to its semantic subjects and chronology.

## Runtime and editor

See PUBLIC_WORKBENCH.md for the public-first interaction architecture and
progressive disclosure across beginner and research use. All views manipulate
the same semantic document.

The workbench app speaks the versioned local API in WORKBENCH_API.md. The Python
runtime loads only registered operations and runs exact evaluation beside
bounded observation. A separate browser presentation record stores node
positions and user controls around the canonical document.

The editor delegates grouping, revision, and import validation to the kernel.
Live observation uses a bounded local transport and a final scope-aware ledger.
The server and browser both correlate messages with an execution identity.

Backend independence is mandatory. Exact rational/integer native kernel first,
symbolic and numerical backends later. Explicit conversion/approximation nodes;
precision and error budgets are part of numerical contracts. Resource exhaustion,
divergence, missing evaluator and mathematical undefinedness are distinct statuses.

Editor design: original graph canvas; typed connector colors plus textual
signatures; editable node form, live property inspector; explicit conditional
domain diagnostics; expandable subgraphs; live tracing on wires; graph history;
keyboard and one-handed capabilities. Geometry independent of semantic document.
Export canonical versioned IR, human-readable equations, exact results and proof
obligations; eventually Lean theorem statements and Nous-compatible operations.

## Collatz reference diagram

Use the odd accelerated map T(n)=(3n+1)/2^v2(3n+1) on positive odd n.
An observed carry stream is not automatically an admissible one.

- Generate: OddPositive × Nat → CollatzTrace.
- Replay: OddPositive × Seq(PositiveNat) × Nat ⇀ CollatzTrace,
  with valid-prefix and window checks.
- Project final state: CollatzTrace → OddPositive.
- Project carry stream: CollatzTrace → CarrySeq.
- Optional origin marker: encode as metadata, not an exponent-zero step.
- Convolution fold: A'=3A, B'=3B+D, D'=D·2^a, starting (1,0,1).
  Result (A*n+B)/D; each prefix must land at an odd integer.
- Segment composition: (A2,B2,D2) after (A1,B1,D1) gives
  (A2*A1, A2*B1+B2*D1, D2*D1).
  This gives an associative exact segment composition on positive denominators.
  Validity of a carry sequence remains seed-dependent.

For n=7 and a=(1,1,2,3,4), the state trace is (7,11,17,13,5,1).
Window evaluation is separate from the data. The replay box consumes observed
carry and does not claim to predict unknown future exponents.

## Engineering phases and gates

### 0 — semantic spike (this package)
- Exact rational scalar expression language, typed AST and primitive registry.
- Conservative polynomial classifier, domain obligations, exact Collatz replay.
- Typed acyclic graph composition.
- Tests: linear/affine/nonlinear, cancellation, partiality, bad wires and exact carry.

### 1 — canonical core + versioned format
- Freeze initial grammar and IR schema; stable IDs, deterministic serialization.
- Choose production systems language after measured prototype constraints.
- Implement portable exact arithmetic backend, explicit error algebra, typechecker;
  structured inputs/outputs and graph normalization.
- Gates: round-trip identity, deterministic graph hashes independent of layout,
  no silent coercion, malformed graph rejection, large exact-integer controls.

### 2 — standard mathematical library
- Structural operators, integers/rationals, number-theory and sequence operations,
  affine/matrix operations and explicit domain/refinement checks.
- Each candidate includes definition, evaluator (if computable), law metadata,
  positive/negative/mutation controls, proof provenance and transfer rules.
- Gates: independently verify core operations, known-result recovery, reject
  contradictory contracts; no property label without derivation or evidence class.

### 3 — semantic inference engine
- Type variables, typeclass solving, shape constraints, domain conditions,
  normalized term DAGs, property transfer, exact domain-specific analyses.
- Inference can return proved/refuted/conditional/unknown, with certificate or
  witness and explicit assumptions.
- Gates: held-out custom forms, opaque functions, cancellation and partial
  functions; no false universal claims in adversarial corpus.

### 4 — workbench MVP
- Create/select/connect/expose/group nodes; enter forms; live exact evaluation;
  inspector, errors, recoverable save/load and export.
- Gates: build reference diagram entirely through UI; edit window; invalid wire
  blocked with actionable reason; graph survives restart and layout changes.
- Test on desktop and phone-accessible inspection.

### 5 — proof and research extensions
- Checked equality rewriting, theorem statements/certificates, optional Lean bridge.
- Structured symbolic calculus, Fourier/character transforms with declared
  conventions, exact matrices/finite fields, analytic approximation contracts.
- SUCC adapter: J*0, Gamma, Ping-Pong, Riemann-Zappa and carry observables only
  after exact definitions/provenance are imported and validated.
- Nous adapter: graph learning, candidate-operation induction, property checks,
  equivalence search, contextual utility, replay and counterexample feedback.
- Gates: imported claims maintain provenance; finite probes do not become proofs;
  search cannot change established semantics without explicit versioning.

## Initial decisions

Python is a disposable executable specification, because this workspace has no
Rust/Lean toolchain and a standard-library prototype is fast to validate.
Production language, renderer and proof assistant integration are provisional. Mathloom is the selected project name. User-directed mathematical definitions remain authoritative.
