# Implementation status

## FIRST THREAD

- Exact typed execution with 36 fixed primitive contracts, seven generic
  operation IDs, and 92 concrete palette signatures. Typed products and
  sequences, named outputs, canonical v2, and explicit v1 migration.
- Composed rational characterization, exact fixed-parameter analysis, and
  retained domain obligations. Unknowns remain explicit beyond the supported
  rules and budgets.
- Local workbench with example controls, typed patching, formula authoring and
  editing, undo and redo, saved sessions, canonical export, sampled plots, and
  textual graph and plot equivalents.
- Typed passive watches, root trace and replay event instrumentation,
  chronological inspection, exact carry and frame evidence, and scoped
  dependency checks. Resource bounds, invalid carry, and cancellation preserve
  accepted evidence with an explicit completion status.

The editor uses one acyclic semantic graph. Formula blocks contain nested
typed expressions. Reusable graph subgraphs, versioned nested event paths,
streaming evidence delivery to browsers, user-defined proof rules, formal proof
integration, and scientific numerical backends remain open. The local runtime
uses cooperative process-local bounds. Large response serialization and any
multi-user deployment need separate design and verification.

The browser suite exercises desktop keyboard and mobile touch flows. Human
newcomer sessions, screen-reader verification, and production packaging remain
provisional-release gates. See FIRST_THREAD.md for commands, observed outcomes,
and the next acceptance experiment.

## Bootstrap record — 2027-01-01

Implemented and locally exercised:
- 13 executable primitive contracts and typed scalar IR with exact rational
  arithmetic, conservative polynomial characterization and domain obligations.
- Typed acyclic graph composition; Collatz iteration and exact convolutional
  carry replay; 2,250 finite direct-vs-replay comparisons in semantic tests.
- Framed run-local observers, finite-scope verdicts, evidence and abort handling;
  cross-property parity/residue relation and mutation control.
- New v1 canonical graph serialization, deterministic hash, strict typed import,
  exact rational serialization, example JSON and local check/run CLI.
- Independent original offline UI concept with 3 fixed templates, live controls
  and numerical plots; 9 targeted JavaScript model assertions, 650 finite carry
  comparisons. Not connected to general-purpose Python runtime yet.
- 39 Python unit tests at bootstrap, Node model tests and CLI example commands.
  See TEST_RESULTS.txt for output of the final local run.

At bootstrap, unverified or beyond that implementation were browser rendering/input and accessibility (the
workspace had a Chromium wrapper without a browser executable); a general graph
editor, shared UI/backend session, user-defined property program, complete type
system, universal inference, production resource sandbox, formal proof checker,
solver suite, performance validation, user testing and release packaging.

Local Python/Node code is a disposable-to-evolvable reference specification.
Do not replace it wholesale without demonstrating semantics on identical
fixtures. Production language and toolkit remain architectural decisions.
Licensing not selected. No automatic proof of research conjectures claimed.

## Independent review update

83 Python tests pass after the plot-connection guard and independent finite
holdouts; browser re-run blocked at startup here. The original FIRST THREAD
checkpoints describe the prior browser run. See FIRST_THREAD_REVIEW.md and
SECOND_THREAD.md for the reproduced evidence and next gates.
