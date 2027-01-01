# Mathloom contributor/agent instructions

## Mission

Make mathematics playable and directly manipulable for the general public
without restricting professional or research-level capability. One semantic
document supports Explore, Construct, Inspect and Research lenses. The node-wire
interface must be original, intuitive, keyboard/touch accessible and connected
to actual computation, not fabricated property reports.

## Ground truth and onboarding

Read README.md, docs/ARCHITECTURE.md, docs/PRIMITIVE_LIBRARY.md,
docs/INFERENCE.md, docs/SEMANTIC_PROCESSOR.md, docs/PUBLIC_WORKBENCH.md,
docs/DOCUMENT_FORMAT.md and docs/ROADMAP.md before expanding the architecture.
Read docs/STATUS.md to recover the actual implemented state and limitations.

Baseline from repo root:
- python3 -m unittest discover -s tests -v
- node tests/test_ui_models.js
- python3 -m mathloom check examples/collatz.json
- python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'

## Load-bearing boundaries

- Mathematical objects, domain/codomain, implementations, property claims,
  proof assumptions, frame transport, and observed values are separate.
- Never silently erase partiality, carries, units, type distinctions, precision,
  coordinates, proofs or information loss. No implicit conversion of incompatible
  wires. Exact semantics and mathematical equivalence are not GUI similarity.
- Static derived properties, finite runtime observations, proof certificates,
  conditional claims, unknowns and refutations must have explicit scope.
  An ordinary successful run is not proof. An unfinished run is not verification.
- Observers passive by default. Preserve original and transported evidence.
  A lossy quotient does not imply its source-level property without a valid rule.
  Conflicting properties in different scopes need not actually conflict.
- Mathematical feedback requires deliberate guarded state or checked fixed-point
  semantics. Do not enable arbitrary executable expressions, plugins or callbacks
  in untrusted graph documents. Explicit budgets and failure/status semantics.
- Do not fake a UI capability, solver, proof, test or performance result. Report
  what ran, what did not and the first verdict-changing next test.
- Keep primitive semantics and format version compatibility; add migrations or
  intentional version changes when meanings change. Do not claim semantic hashes
  prove extensional equivalence.
- No mandatory paid service or private account for foundational local use.

## Working method

Build small vertical slices, run positive, negative, unknown, mutation and
held-out tests, keep change sets reviewable, record commands/results and gates.
Prefer shared semantic IR and contract-driven UI over independent duplicated
logic. Avoid premature production language/renderer commitments without an
actual measured reason. Preserve executable reference prototype while evolving
the real workbench. Use primary documentation for any new dependencies. Do
not select a repository license or make changes to publication/access policy
without owner approval. Do not force-push or override a concurrently updated ref.
