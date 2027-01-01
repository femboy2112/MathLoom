# Semantic preprocessor, live observers, postprocessor (SCOPE)

Mathloom should compute two related things: a mathematical output and an
evidence-bearing execution ledger of explicitly selected properties, including
their behavior under different declared reference frames.

## Architecture

1. **Before execution: semantic preprocessor.** Read primitive contracts,
   custom morphism descriptions, graph, desired properties and reference frames.
   Typecheck observation expressions, bind their domain and quantifier, derive
   static properties and proof prerequisites, and choose suitable instruments
   (exact arithmetic, symbolic normalization, checked proof, finite monitoring,
   interval bounds or counterexample search). Select evaluator only if the
   declared semantics and requested observational contract are preserved.
2. **During execution: property transport.** Execute the typed dataflow graph.
   Emit immutable mathematical events with stable graph/node/port ID, expression
   representation, chronological index, frame, backend/version and provenance.
   Attach evidence and unresolved prerequisites to graph edges and property
   judgments. Observe transitions as well as values.
3. **After execution: semantic postprocessor.** Close the explicitly requested
   scope; fold evidence under the corresponding quantifier/temporal predicate,
   resolve conditional obligations when possible, extract counterexample
   witnesses and output a property-status vector alongside ordinary results.

An encounter with a counterexample may terminate a *property check*, but must
not silently terminate, modify or re-route the main mathematical computation.
Passive observation is the default. Explicitly selected active instruments may
guide probing/optimization subject to semantic contracts and resource limits.

## Property programs

A watch is more than a Boolean predicate. A production specification needs:

- stable property ID, definition and version;
- typed subject(s), including morphism, value, transition, edge, path or diagram;
- context and assumptions; source and reference frame; transport definition,
  kind and its proof/limitations;
- scope: per event, all observed events, some event, terminal value, fixed
  window, whole path, chronology-relative, universal quantified claim;
- prerequisites and dependencies on other properties;
- evidence method, precision/error policy, expected coverage and stop policy;
- output: truth status, evidence class, witnesses, provenance and remaining
  obligations.

FIRST THREAD compiles declarative schema 1 watches against a closed, typed
registry of sources, frames, predicates, and `all` or `terminal` selectors.
Run events carry an ordinal and stable subject/index key, plus their origin.
The origin selector distinguishes live execution, projection from a trace value,
and a completed source value. The Python API also supports trusted callbacks.

WEFT adds schema 2 scope selectors and structured event identities. An event
names its run, module instance path, node or named port, nested term path,
index, kind, origin and source component. For example `window/replay/trace/0`
selects the first nested argument call in `trace`. Trace aliases can retain
projected states while the original call retains live execution events.

Source, module and run boundaries close independently. A terminal source
watch can close before an unrelated outer operation fails. A terminal module
watch stays open if one of its own scheduled operations fails. Coverage also
tracks retained matches. Closure alone does not establish complete coverage.
The computation lane and module-boundary lane have independent retention
limits, so adding a boundary does not displace comparable evidence.

## Reference frames and reduction

Use explicit transport F:X→Y, with kind:
- invertible coordinate change (an inverse and relevant preservation laws);
- quotient / projection (potential information loss);
- observable (may collapse distinctions);
- approximation (error bounds, convergence and precision policy).

A property P in X and property Q in Y may be related by
P(x)⇒Q(F(x)), Q(F(x))⇒P(x), P(x)⇔Q(F(x)), or no established implication.
The processor must not assume equivalence solely because F is called a frame.

Always preserve original values, transport results and transport provenance
(subject to an explicit retention policy); do not infer a source-level property
from a lossy residue/spectrum unless the required implication is certified.
If a future monitor compares quantities across frames/branches, align
chronology, domains, units, orientation and basis first.

## Interaction graph of properties

In parallel to the dataflow graph, compile a directed network of property
judgments tied to subjects and scopes. Its arcs represent explicit proof rules,
conditional dependencies, implication, incompatibility, equivalence or
observation requirements. For example, a valid carry identity can imply a
modular consequence, while a missing carry invalidates that route. Rules
require their assumptions, not merely compatible statuses. Co-occurrence is
not evidence of a mechanism; learn candidate rules but certify separately.

For each transition n→m with carry a in accelerated Collatz:

  3n+1=2^a m

  => 2^a m ≡ 1 (mod 3)

  => m ≡ (-1)^a (mod 3)

This is an exact mathematical dependency between two different projections of
a chronological event: the dyadic expenditure parity and the ternary landing
residue. It does not establish trajectory convergence, and it does not require
a universal monotonic descent claim.

The processor checks the exact identity and the transported relation
independently. A versioned rule joins evidence on the same event key and derives
the expected residue from a checked identity in the native frame. The ledger
retains both measured and derived results, the rule assumptions and its scope.
Tests exercise a mutated relation and a mutated transport whose result can still
pass the target predicate. Missing prerequisites and incomplete scopes remain
visible in rule status.

## Verdict semantics

Use separate run status, property status, and evidence class:
- **Verified (finite scope):** matching observations exist, declared scope
  completed normally, all selected checks true. This is not universal proof.
- **Did not hold:** a valid witness falsifies the selected property on its
  selected scope. A counterexample to an all-events watch remains valid
  even if the run later aborts.
- **Indeterminate:** no observations, unresolved domain/frame, inconclusive
  computation, observer failure, or incomplete scope without decisive witness.
- Future: conditional, not applicable, conflicting evidence, formally proved,
  refuted universally by a valid counterexample; define these with explicit
  contexts and evidence, not labels inferred from execution alone.

For terminal watches, failure to halt normally keeps the terminal verdict
indeterminate. A false intermediate event does not refute a terminal predicate.
For all-events watches, empty matched scope is indeterminate by deliberate
monitor-coverage policy; distinguish that from logically vacuous quantification
if the user instead asks a formal empty-domain question.

Keep actual run outcomes separate (normal halt/window completion, convergence,
explicit user stop, resource budget, mathematical undefinedness, backend error).
Current workbench runs distinguish normal completion, expected mathematical
undefinedness, cooperative budget exhaustion, and cancellation. Passive
retention limits can leave observation coverage incomplete while the exact
calculation completes. A retained counterexample still refutes its stated
all-event property.

## Acceptance tests

The observer suite covers the bootstrap controls and the live, typed runtime.
- Positive controls: odd-positive Collatz states, exact carry identity, ternary
  nonzero residues, terminal 1 at window 5.
- Negative/mutation: strict chronological descent fails at 7→11; opposite
  parity/residue relation fails; terminal 1 fails at window 4.
- Null: missing events, zero-transition window, inconclusive predicate.
- Observer failure: broken transport and non-Boolean predicate become
  indeterminate without changing calculation result.
- Abort: preserve witnessed failure, do not certify an unfinished scope.
- Frame: preserve original state and reduced residues; do not mark frame
  transport itself certified.
- Names: prevent collisions with derived trace observation paths.

The local browser protocol delivers best-effort chronological records and an
authoritative final ledger. Interruption keeps delivered evidence open. Replay
or resume after disconnect, multi-input/time joins, and formal proof checking
remain open. The next delivery experiment should check a slow subscriber and
a reconnect against a persistent bounded ledger while preserving scope and
chronology across delivery gaps.

This architecture provides Nous with rich learning data: which properties were
preserved, under which transformation and conditions, where the first failure
appeared, and what evidence would distinguish surviving hypotheses.
