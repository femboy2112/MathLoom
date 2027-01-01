# FIRST THREAD checkpoints

## Bootstrap recovery

The baseline was reproduced from `ce5ea82de543a446f6941732e381a897576a4306` in a clean detached worktree. The verification environment ran Linux x86-64, Python 3.12.14, Node 24.22.3, Git 2.56.1, and installed Chromium 156.0.8078.79.

| Command | Observed result |
|---|---|
| `python3 -m unittest discover -s tests -v` | 39 passed |
| `node tests/test_ui_models.js` | 9 targeted assertions and 650 direct-versus-replay comparisons passed |
| `python3 -m mathloom.demo` | Exact scalar characterization cases and Collatz windows 0–5 printed |
| `python3 -m mathloom.observe_demo` | Completed result 1 with 21 events, a strict-descent counterexample, and an indeterminate unmatched watch |
| `python3 -m mathloom check examples/collatz.json` | Valid, digest `d025971b8d45ca982b36e30f9c5feca560f141f3f53980e7f0ac8d95e3ada95f` |
| `python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'` | `{"result": 1}` |

The browser editor acceptance gate applies to the integrated workbench. The bootstrap JavaScript checks exercise its standalone concept's computation model.

## Gate checkpoints

| Gate | Checkpoint and verdict | Evidence and remaining boundary |
|---|---|---|
| A · Exact kernel and IR | `a42702d` · implemented | V1 digest and CLI result reproduced. V2 supports products, sequences, typed literals, and named results. The library has 36 fixed primitive IDs and seven generic IDs. Fifteen focused tests cover migration, typed contracts, normalization, signed division, carry, and limits. Inference covers a bounded exact fragment. |
| B · Shared editor | `0e8b5cd` · working vertical slice | Local API, editable block-and-wire diagram, formula compiler, exact values, sampled graph views, keyboard and touch input, undo and redo, save and open, catalog and explicit conversions. The browser exercises the real server and imports the original JSON text through the strict decoder. Reusable graph-level subgraphs are still open. |
| C · Semantic observatory | `c333298` · working vertical slice | Declarative typed watches, live root trace events and bounded chronological reports. Native values, lossy frames, rule assumptions, and first counterexamples survive scope-aware inspection. Twenty-eight observer tests include wrong-rule and wrong-transport mutations, interrupted scopes, origin selection, and passive retention. Browser delivery currently returns the report at completion. |
| D · Public quality | Final verification commit · functional checks passed | The 1440px desktop and 390px touch flows passed in Chromium. The editor provides text equivalents, keyboard port activation, and a plot-adjacent mobile control. Newcomer sessions, screen-reader checks, and production packaging are still open. |

## Reproduce the integrated run

```sh
python3 -m unittest discover -s tests -v
node tests/test_ui_models.js
python3 -m mathloom.demo
python3 -m mathloom.observe_demo
python3 -m mathloom check examples/collatz.json
python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
python3 -m mathloom run examples/division.json --inputs '{"a":"-13","b":"-5"}'
npm ci --prefix tests/browser
CHROMIUM_PATH=/usr/bin/chromium npm test --prefix tests/browser
git diff --check
```

The integrated run passed 79 Python tests, 9 Node model assertions, 650 finite
direct-versus-replay comparisons in the standalone UI model, and three Chromium
flows using Playwright 1.62.1. The v1 Collatz digest matched bootstrap. The
Collatz CLI returned `1`. The v2 CLI returned quotient `3` and remainder `2` for
`-13` divided by `-5`.

The browser checked a fixed-parameter plot certificate against the joint map,
created and edited a line with typed wires, refused and repaired a bad wire,
and saved and reopened v2 state. It also rejected duplicate keys and preserved
an integer above JavaScript's safe range. The touch flow changed the Collatz
window, checked the accepted carry prefix, inspected the raw first witness and
the lossy frame, and authored a typed terminal watch. Cancellation and retention
limits were verified in the Python tests. Each reported proof or observation
keeps its recorded scope.

## Next unresolved frontier

Give a reusable typed subgraph a portable definition and stable nested event
paths. The first acceptance test should wrap a partial rational operation and
a carry-consuming trace, then compare flat and encapsulated forms on valid,
undefined, and interrupted runs. The candidate passes when output and domain
obligations agree and the selected raw events, frame provenance, and first
counterexample can be matched through the declared path mapping. A follow-up
browser session should observe a new user building and inspecting that box
with keyboard, touch, and a screen reader.
