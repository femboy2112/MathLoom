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
