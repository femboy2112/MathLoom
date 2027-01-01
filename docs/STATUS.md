# Bootstrap status — 2027-01-01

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

Unverified or not implemented: browser rendering/input and accessibility (the
workspace had a Chromium wrapper without a browser executable); a general graph
editor, shared UI/backend session, user-defined property program, complete type
system, universal inference, production resource sandbox, formal proof checker,
solver suite, performance validation, user testing and release packaging.

Local Python/Node code is a disposable-to-evolvable reference specification.
Do not replace it wholesale without demonstrating semantics on identical
fixtures. Production language and toolkit remain architectural decisions.
Licensing not selected. No automatic proof of research conjectures claimed.
