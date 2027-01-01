# OPERATION SECOND THREAD — WEFT

## Mission

Make a diagram become a reusable mathematical instrument without losing its
meaning, domain, chronological evidence or public usability. FIRST THREAD gave
Mathloom an actual kernel-backed editor. WEFT must allow a user to assemble,
encapsulate, reuse, and inspect an operation as naturally as adding a standard
primitive. Then prove that encapsulation does not silently alter observable
semantics, and enable a responsive, understandable observatory.

Read FIRST_THREAD_REVIEW.md and reproduce the reviewed baseline before work.
Do not restart the project or replace verified functionality merely to choose
a preferred language/framework. Continue the versioned Python semantic
specification and actual connected editor unless measured constraints justify
an adapter/change. Retain all carry, scope and provenance.

## Gate 0 — reproducibility and honest public preview

- Establish branch/head/base, tests, browser executable, toolchain. Run Python,
  Node model checks, CLI examples, real browser suite, CI checks. A browser
  startup failure is an access-gap, not a usability result. Use CI/browser
  environment that really exists instead of reporting mock layout validation.
- Confirm point-only plots for unsampled poles and connected sampled preview
  for fully certified polynomial slices; make exact/approximate interpretation
  visible. Add browser regression on fixed-input vs joint properties.
- Preserve browser CI as distinct gate and artifact logs. Keep local
  one-command launch documented. Test readable error paths.

## Gate 1 — portable reusable mathematical boxes (core frontier)

- Introduce a versioned hierarchical document/definition registry. Separate
  immutable definition identity/version/semantic digest from instance identity,
  presentation, argument bindings and execution history. Declare external
  inputs, named output ports, internal DAG, per-port type, side conditions and
  effects. Start with concrete types; generalization only with sound rules.
- Compiled graphs resolve definitions deterministically; reject recursively
  referenced/cyclic definitions, ambiguous IDs, malformed imports, mismatched
  types, stale definitions and invalid paths. No executable source/plugin
  loading. Bound expansion depth, total nodes/events, work and size.
- Specify compatibility/migration for v1/v2; no reinterpretation of existing
  documents or graph hashes. A hash is a versioned identity, not equivalence.
- Implement one or more reusable modules wrapping a scalar rational operation,
  structured named outputs and a carry replay. Represent named outputs with
  explicit boundary/projection semantics rather than implicit type coercion.
- Inference propagates module input bindings and unresolved obligations. Global
  polynomial/conditional analysis must respect internal evaluation order,
  unused-but-executed partial operations and registry versions.
- **Flatten vs encapsulate** test harness with a declared bijection between
  comparable event paths/observations. Test valid, undefined, aborted,
  cancellation/retention and dead-node partiality cases. Equal results alone
  do not establish equivalent observed history. Different effect/order can
  make an extensional equality unsuitable for an observational rewrite.

## Gate 2 — hierarchical semantic observatory

- Versioned event identity includes run, module instance path, node/call path,
  state/transition index, event kind and origin; no collision when reusing the
  same definition twice. Stable paths must survive layout changes; mappings
  describe regrouping/flattening without assuming identical path strings.
- Instrument nested term calls as well as module execution; accepted prefixes
  survive invalid carries, cancellation and resource stops. Preserve original
  events separately from reconstructed/projected traces. Do not claim
  projection equals live origin; explicitly test nested identity(trace).
- Watch catalog describes nested paths, types, scopes, frames and limits.
  Allow terminal relative to explicitly completed module/selector scope;
  whole graph abortion must not silently certify an unfinished inner scope
  (or erase a witnessed completed sub-scope). Declare scope closure events.
- Generalize cross-property rule references from hard-coded carry rule to
  typed, versioned, scoped rule contracts with prerequisites, event alignment,
  counterexamples and evidence classification; start with fixed trusted rule
  registry rather than unrestricted user-authored theorem rules. Preserve the
  Collatz exact identity -> parity/residue law and mutation controls.
- Stream bounded event batches to the browser using a documented local protocol
  (e.g. NDJSON or SSE with request/version/run identity); final ledger remains
  authoritative for closed scopes. Cancellation and superseded edits must not
  attach stale events to a newer graph/result. Test interrupted stream, back
  pressure/retention and unknown coverage. Keep passive monitoring semantics;
  explicit opt-in for perturbative/active probes.

## Gate 3 — make reuse intuitive in the public workbench

- Select a connected or valid acyclic subgraph; identify boundary incoming
  sources and outgoing consumers/results; group into a named box, inspect
  inputs/outputs, expand/edit, instantiate again, and ungroup with explicit
  path mapping. Preserve execution order and unused-but-executed operations.
  If grouping cannot preserve semantics/order, give an actionable rejection.
- Portable custom box library: export/import a definition and dependency set;
  manifest and version, reusable in future documents, no unknown code loading.
  Definition edits produce explicit versions or migrations; differentiate
  editing an instance's parameter from changing a shared definition.
- Give simple operation search/labels/default examples, visible typed ports,
  input sliders, keyboard wiring, touch-friendly actions, semantic zoom and a
  breadcrumb to enter/exit a box. Same document in Explore and Inspect;
  professional details optional, not a separate graph.
- On graph/edit failure retain the last valid result marked stale and explain
  repair. Undo/redo and recovery must preserve complete semantic documents.
  Autosave remains local; test roundtrip, duplicate IDs, malformed files,
  resource limits, interrupted requests, nested watch selection and rendering.
- Real browser acceptance: create line from scratch, group into reusable
  "Scale and shift" box, duplicate with distinct bindings, save/load, inspect
  a nested carry witness and frame, reject invalid wire and resume; desktop
  keyboard and 390px touch. Verify render with real browser, then recruit
  unprimed novice and non-mathematician technical users for task-based usability
  sessions; test screen-reader navigation. Don't infer human usability from
  automation alone. If participants unavailable, write scripted study protocol
  and report evidence gap rather than invent feedback.

## Gate 4 — meaningful first generalization beyond scalar mathematics

Only after the core gates are sound, expand a vertical slice rather than
collecting disconnected primitives. Prioritize typed vectors/matrices or
structured exact sequence operations, explicit dimensions/basis, and linked
visualization. Choose an applied example with known exact outputs (e.g. 2D
matrix transformation of points), compare explicit reference implementation,
monitor preserved or lost properties and show meaningful numerical/symbolic
scope. An optional bounded dynamical iteration uses explicit state, window and
stop semantics; unguarded feedback stays rejected. Include a public-friendly
example and a professional inspection path. No fake Navier–Stokes, ER=EPR, or
open-problem solver claims.

## Checkpoints and stop conditions

The [implementation and verification record](WEFT_CHECKPOINTS.md) reports the
delivered slice and remaining acceptance work for these gates.

At each gate: actual commit, reproduction commands, positive/negative/null
and mutation controls, proof/measurements distinction, remaining blockers,
UI and IR compatibility, and next verdict-changing experiment. Work in reviewable
commits, keep the old v1/v2 example corpus passing. Independent holdouts and
real browser tests matter; do not optimize reported test counts at cost of scope.

Merge only after validated baseline and concrete gates relevant to the changes.
Treat production licensing, package distribution, trademark, multi-user
deployment and formal research proofs as separate owner/verification decisions.
The expected deliverable is an integrated, reusable, portable, observable
mathematical workbench vertical slice; not a release claim.
