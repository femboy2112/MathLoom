# Mathloom development roadmap

The user has chosen Mathloom as a public-facing original visual mathematics
instrument: friendly enough for a person encountering algebra for the first
time, expressive enough for professional signal processing or research
experiments. The six architecture documents are normative technical intent.
The status file is evidence of actual capabilities.

## Operation FIRST THREAD — next major implementation round

Goal: connect a real interactive editor to the shared semantic IR and observer
runtime, not a better-looking hard-coded demo. Deliver a coherent, demoable
vertical slice with durable artifacts and reversible milestones.

See [the checkpoint record](FIRST_THREAD.md) for implementation evidence and
the current verdict on each gate.

### Gate A — recover and harden the semantic kernel
- Re-run baseline and record toolchain, test coverage, environment limitations.
- Preserve versioned canonical JSON and exact arithmetic; extend format with
  structured port types, product/multi-output nodes and explicit effect/domain
  metadata only with migration/versioning tests. No arbitrary code loading.
- Separate primitive definitions from evaluator and property rules; immutable
  versions, typed inputs, outputs, laws, concrete counterexamples and evidence.
- Implement structural identity, pair/project, constants, Nat/Int/Rat, sequence
  slice/concat/fold and carry operations progressively. Every exposed primitive
  must have a precise contract and meaningful positive/negative tests.
- Extend property inference across composed graphs (not just scalar expression),
  add conditional domain-aware rational normalization where sound. Distinguish
  global equivalence from equal value in a particular run. Held-out adversarial
  forms include zero denominators, cancellation, nonlinear-but-global linear
  expressions, incompatible shapes and opaque operators.

### Gate B — bind the UI to the actual semantics
- Implement a local, optional thin execution boundary with explicit versioned
  request/result/error schema and resource cancellation plan. Prefer in-process
  or local worker approach; avoid mandatory account/network.
- Render document-defined graph, palette/search, per-node ports, editable input
  controls and live plot. Create, connect, disconnect, delete, reorder safely,
  explicit conversion suggestion, undo/redo, save/load and basic subgraphs.
- Surface actual kernel property report, exact result, preview vs exact status
  and witness evidence. Do NOT duplicate template property logic or simulate
  unsupported backend work. Preserve original interactive visual language.
- One canonical document, no separate beginner/pro graph. Explore/Inspect
  progressive disclosure, keyboard-only and touch paths, focus, meaningful
  labels and textual graph/plot equivalent. Public-first design is core scope.
- Real browser tests: desktop and narrow mobile (390px), create and edit a line,
  load Collatz, adjust window, inspect carry/frame/witness, reject bad wire,
  save/reload, verify rendered result against kernel. Browser startup failure
  is an explicit gate not waived by Node model tests.

### Gate C — semantic observatory
- Declarative typed watches (all/terminal initially), event keys, exact frame
  transport metadata, raw and transported views, chronological trace selectors.
- Stream internal events; separate verified finite runs from theorem status.
- Build property dependency/interaction graph; rule certificates and scope,
  counterexamples, missing observations and abort handling. Include collatz
  parity–ternary residue relation and mutation control.
- Inspector exposes first counterexample, status reason, frame, scope and
  evidence. Alternative evaluator must preserve the requested observation
  contract; same output alone may not preserve chronological history.

### Gate D — public quality and provisional release
- Newcomer can edit/evaluate line and parabola without explanation.
- Hobbyist loads Collatz and visually understands signal/window distinction.
- Technical user can create a meaningful custom exact computation; knows why
  an invalid wire was refused and can correct it. Product schema is consistent.
- Check mobile and desktop, accessible behavior, slow-task/cancellation and
  lossless reload. Preserve versioned artifacts, quickstart, architecture,
  limitations and reproducible test results.
- No public claims of solving open problems. Evaluate on real human usability
  sessions in subsequent rounds; browser tests alone do not prove intuitive UX.
- Select licensing, name/trademark/domain formalities and production distribution
  only with owner decisions; repository is public but no license selected yet.

## Later tracks (not blockers for first useful editor)
- Structured algebra, finite fields, linear algebra, symbolic calculus and
  transformation conventions; scientific numerical runtime and visualization,
  matrix/tensor/state/complex surfaces, PDE discretization and residual monitoring.
- Multibackend exact/numeric/symbolic execution with explicit error/convergence
  policy and deterministic trace-aware rewriting.
- Lean proof statements/certificates and Nous shared semantic graph adapter;
  import SUCC mathematical definitions and proofs with provenance.
- Research experiments around spectral geometry, Collatz, PDEs and ER=EPR:
  tools and evidence management, not a promise to settle unsolved problems.

## Checkpoints

At each gate: baseline and current tests, commit/branch, completed artifacts,
known limitations, unresolved obligations, and next falsifiable acceptance
check. If a gate is blocked, do not fake it; work on independent useful pieces,
record access/pathway/probe boundaries and preserve reproducible state.

## SECOND THREAD — WEFT

The [independent review](FIRST_THREAD_REVIEW.md) reproduced FIRST THREAD and
identified the [next integrated round](SECOND_THREAD.md): reusable hierarchical
boxes, nested event identity/scope, live evidence and approachable reuse.
