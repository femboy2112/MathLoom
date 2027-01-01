# WEFT checkpoints

## Gate 0 · Reproduced baseline

The base is `7fa0525bb09b9d7dd6a29a446ba6f3771bfac868`, latest `main` at the
start of WEFT. Validation ran in a clean detached checkout with Python
3.12.14, Node 24.22.3, Playwright 1.62.1, and Chromium 156.0.8078.79 on Linux.

| Command | Observed result |
|---|---|
| `python3 -m unittest discover -s tests -v` | 83 passed |
| `node tests/test_ui_models.js` | Nine model assertions and 650 finite replay comparisons passed |
| `python3 -m mathloom check examples/collatz.json` | Bootstrap digest `d025971b8d45ca982b36e30f9c5feca560f141f3f53980e7f0ac8d95e3ada95f` |
| `python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'` | Exact result `1` |
| `python3 -m mathloom run examples/division.json --inputs '{"a":"-13","b":"-5"}'` | Quotient `3`, remainder `2` |
| `npm ci --prefix tests/browser` then `CHROMIUM_PATH=/usr/bin/chromium npm test --prefix tests/browser` | Four Chromium flows passed, including the unsampled-pole and fixed-parameter scope checks |

GitHub Actions reported success for this base. [Baseline workflow](https://github.com/femboy2112/MathLoom/actions/runs/53112603602)

## Implementation checkpoints

| Gate | Commit | Observed result |
|---|---|---|
| 1 · Portable IR | `022ff1d` | Nine focused tests covered v1/v2 compatibility, pinned definitions, named ports, duplicate and stale definitions, cycles, expansion bounds, and composed domain obligations. A seeded holdout compared 240 group/ungroup cases, including 165 defined and 75 undefined computations. |
| 2 · Nested observatory | `246a9e8` | Eleven focused tests covered nested execution versus trace projection, reuse, scope closure, finite rule alignment, cancellation, passive failure, and separate retention for boundary events. |
| 3 · Workbench and live transport | `6eb4a92` | Real keyboard and 390px touch flows covered grouping, reuse with separate bindings, publishing one revision, save/open, portable bundles, nested evidence, invalid carry recovery, and interrupted delivery. |
| 4 · Exact point transformation | `6eb4a92` | A reusable matrix box shares a pinned dot-product definition. Rotation, shear, and zero matrices were checked against independent exact arithmetic. The browser presents exact coordinates and a finite squared-length witness. |

In the flat-versus-encapsulated acceptance experiment, the ordered comparable
events matched under the declared path mapping. The suite checked exact named
outputs, domain obligations of an unused partial operation, accepted carry
prefixes, raw and transported evidence, frame provenance, rule applications,
and first witnesses. Controls included an invalid carry, a zero denominator
after trace completion, event-aligned cancellation and resource stops, and
equal computation-event retention limits. An added module boundary has its
own closure and retention budget. A source-local terminal finding can survive
a later interruption while a run-relative terminal finding remains open.

The HTTP test received a live nested transition before cancelling the actual
evaluation. The browser interruption test forwards a real kernel stream through
a test relay that cuts its final frame. The browser then shows open evidence
and keeps the previous exact result marked stale until a fresh run completes.

## Integrated reproduction

```sh
python3 -m unittest discover -s tests -v
node tests/test_ui_models.js
node --test tests/test_weft_ui.mjs
python3 -m mathloom check examples/collatz.json
python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
python3 -m mathloom run examples/division.json --inputs '{"a":"-13","b":"-5"}'
python3 -m mathloom run examples/weft_line.json --inputs '{"x":"2","m":"3/2","b":"1"}'
python3 -m mathloom run examples/weft_collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
python3 -m mathloom run examples/weft_plane.json --inputs '{"x":"3/2","y":"2","matrix":[["0","-1"],["1","0"]]}'
npm ci --prefix tests/browser
CHROMIUM_PATH=/usr/bin/chromium npm test --prefix tests/browser
git diff --check
```

112 Python tests, five new Node tests, the nine model assertions and 650
replay comparisons, and eight Chromium flows passed locally. The standalone
Collatz digest and result matched baseline. The named v3 replay returned
`last_state=1` with carries `[1,1,2,3,4]`. The matrix example returned
`x=-2`, `y=3/2` and zero squared-length change for the selected rotation.

## Next unresolved frontier

Edit a full nested DAG in place and migrate an interface version through
explicit port and event-path bindings. Start with a box that exposes a
partial operation and a carry result. Add or rename a port, rebind one
instance, and verify that old pins still reproduce their results and that
only explicitly mapped observations move. Retest undefined and interrupted
case behavior. Larger streams also need a retained-log replay/resume contract.

Human newcomer and screen-reader sessions remain open. The scripted
[usability protocol](WEFT_USABILITY.md) records what to observe in those sessions.
