# Mathloom

**See mathematics come together.**

An original visual mathematical workbench for curious beginners, students,
hobbyists, engineers and researchers. Connect operations as boxes, play with
equations and see their effects, and inspect the properties and proof obligations
that follow a mathematical computation. Category theory is the compositional
foundation, not a prerequisite for using the tool.

## Open the workbench

From a checkout, start the local server with Python 3.12 or later.

```sh
python3 -m mathloom.workbench
```

Open `http://127.0.0.1:3000`. Change the slope in **Line**, move the parameters in
**Parabola**, or choose **Collatz** and change the step window. Select a block to
see its inputs and output. Select an output port, then an input port to connect
them. **Inspect** opens the contracts, chronological evidence, and reference
frames. The editor uses the local exact kernel and works without an account or
an internet connection.

To reuse part of a diagram, choose **Select blocks**, pick consecutive operations,
and choose **Group selected**. Open the box to see its internal diagram, or keep
it in your local library and add another instance with different inputs. A box
can be saved with the workspace or exported with its dependencies. Try
**Reusable carry replay** for nested evidence, or **Transform a point** to edit
an exact 2×2 matrix and see where a point lands.

The [standalone concept](ui/Mathloom_workbench_demo.html) is also available as
one offline HTML file with its original three fixed examples.

## Verify the kernel and editor

The semantic kernel and local server use the Python standard library.

```sh
python3 -m unittest discover -s tests -v
node tests/test_ui_models.js
node --test tests/test_weft_ui.mjs
python3 -m mathloom.demo
python3 -m mathloom.observe_demo
python3 -m mathloom check examples/collatz.json
python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
```

The Collatz result should be 1. Exact rational inputs can use JSON strings
(e.g. `"3/2"`). See the line example and document format.

The separate browser suite starts its own local server. Use a compatible
system Chromium or install the Playwright Chromium build.

```sh
npm ci --prefix tests/browser
npm exec --prefix tests/browser -- playwright install chromium
npm test --prefix tests/browser
```

Set `CHROMIUM_PATH` to the executable path to use an installed Chromium.

## Architecture

| Layer | Responsibility |
|---|---|
| Semantic IR | Versioned typed terms, diagrams and mathematical meaning |
| Core library | Exact arithmetic, composition, evaluation and contracts |
| Math library | Definitions, laws, properties, rule and evidence metadata |
| Semantic processor | Preprocessing, frame-aware observation and final property ledger |
| Workbench | Visual construction, live exploration, inspection and research |

## Durable plans

- [Architecture](docs/ARCHITECTURE.md)
- [Primitive library](docs/PRIMITIVE_LIBRARY.md)
- [Generalized characterization](docs/INFERENCE.md)
- [Semantic processor](docs/SEMANTIC_PROCESSOR.md)
- [Public workbench UX](docs/PUBLIC_WORKBENCH.md)
- [Canonical document format and migration](docs/DOCUMENT_FORMAT.md)
- [Local workbench API](docs/WORKBENCH_API.md)
- [Implementation roadmap / FIRST THREAD](docs/ROADMAP.md)
- [FIRST THREAD checkpoints](docs/FIRST_THREAD.md)
- [WEFT checkpoints](docs/WEFT_CHECKPOINTS.md)
- [WEFT usability study protocol](docs/WEFT_USABILITY.md)
- [Actual status and limits](docs/STATUS.md)
- [Bootstrap test output](docs/TEST_RESULTS.txt)
- [Contributor and agent instructions](AGENTS.md)

## Current status

WEFT adds reusable graph-backed boxes, explicit definition versions, and live
nested evidence to the local workbench. Domain obligations, carry replay,
finite-run verdicts, and canonical interchange remain part of every diagram.
See the status file for the current coverage of editing, rendering, and proof
support.

Public repository. License decision pending; publication alone does not grant
a reuse license.

## Next frontier

- [Independent FIRST THREAD review](docs/FIRST_THREAD_REVIEW.md)
- [SECOND THREAD — WEFT](docs/SECOND_THREAD.md)
