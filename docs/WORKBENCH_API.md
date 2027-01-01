# Local workbench API v1

Run `python3 -m mathloom.workbench` from the repository root. The same local
server serves the browser assets and the exact Python runtime. The default
address is `127.0.0.1:3000`. Use `--port` for a different local port.

POST bodies are JSON objects with `"version":1`. Success replies include
`"version":1` and `"ok":true`. A refusal includes `"ok":false` and an `error`
object with `code` and `message`. An accepted run can still terminate with
undefined mathematics or an interrupted execution status.

| Route | Request fields | Success fields |
|---|---|---|
| `GET /api/v1/bootstrap` | | `catalog`, `examples`, `watch_catalog`, `limits` |
| `POST /api/v1/check` | `document` | `document`, `sha256`, `analysis`, `output_type`, `watch_catalog` |
| `POST /api/v1/open` | `text` (raw file content) | canonical `document`, `workspace` metadata or null |
| `POST /api/v1/formula` | `formula`, `inputs` (named sort map) | `term`, `output_type`, `analysis` |
| `POST /api/v1/run` | `document`, `inputs`, optional `watches`, `plot`, `run_id` | `status`, `output`, `values`, `report`, `plot`, optional `run_id` |
| `POST /api/v1/cancel` | `run_id` | `cancelled` indicates whether an active run received the request |

Use exact values like `"3/2"`, `"1.5"`, or `"9007199254740993"`. Safe JSON
integers are accepted for convenience. Products and sequences use arrays.
Carry signals retain their declared role and use arrays of positive exact integers.
Numerical values in server replies use strings. Booleans, counters, schema
versions, event indexes, and ordinals retain their native JSON types.
File open validates the original JSON text, including duplicate keys, and
rejects workspace input numbers that would lose digits in JavaScript.

## Computation and observations

`/check` characterizes the entire typed graph without running the selected
inputs. For example, `m*x+b` is quadratic as a joint expression in `m`, `x`, and
`b`. A plot that varies `x` can report a separate affine certificate scoped to
its fixed exact `m` and `b`. Conditional normalization preserves the original
domain predicates, including singularities in algebraically canceled terms.

Run outcomes include `completed`, `undefined`, `cancelled`, and
`budget_exceeded`. An interrupted computation can retain its completed source
values and early events. The report includes finite scope, coverage, native
and transported values, frame provenance, first counterexample where present,
and rule checks on joined event keys. The workbench returns the report at the
end of the request. The kernel emits instrumented events during evaluation.

To author a watch, send a list of records such as this one.

```json
{"schema":1,"id":"carry","source":"trace.transition","predicate":"carry_identity","frame":"native","quantifier":"all","origin":"execution"}
```

The catalog lists typed sources, predicates, frames, and origin selectors.
Omitting `watches` enables complete default groups on a bounded selection of
trace sources. `report.default_watch_selection` records included and omitted
sources. An explicit empty list disables findings while preserving chronology.
Frame transport may merge distinguishable native values. A finite report tracks
the evidence established in its selected frame and scope.

An optional plot is `{"input":"x","min":"-6","max":"6","samples":49}`. The
kernel evaluates every requested sample exactly while the browser approximates
coordinates for display. An undefined sample yields `y:null` and an error
message. The plot includes a `connection` policy: `continuous-polynomial` only
when exact full-domain polynomial normalization certifies the selected slice;
otherwise `samples-only`. Point samples alone cannot establish absence of
unsampled poles or other discontinuities. A connected curve is a polyline
preview of the polynomial, not a proof of arbitrary continuity. An interrupted
plot has its own status, independent of the exact
point computation and observation verdicts.

## Bounds and cancellation

The server caps HTTP body bytes, ports, nodes, parallel compute slots, retained
events, watches, and plot samples. The workbench runtime applies cooperative
time, work, exact-bit, and value-size budgets. A separate cancel request signals
the active run at its next checkpoint. A request cancelled during validation can
return an error envelope before evaluation has any evidence to report. An
interrupted observation scope keeps its own verdict and coverage.

The listener is designed for local, single-user work. Execution uses a closed
primitive and watch registry in the server process. Formula compilation accepts
restricted expressions and rejects general Python constructs. The app has no
account, external service, or runtime package dependency.
