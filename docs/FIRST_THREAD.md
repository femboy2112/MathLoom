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
