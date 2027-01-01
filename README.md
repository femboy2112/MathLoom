# Mathloom

**See mathematics come together.**

An original visual mathematical workbench for curious beginners, students,
hobbyists, engineers and researchers. Connect operations as boxes, play with
equations and see their effects, and inspect the properties and proof obligations
that follow a mathematical computation. Category theory is the compositional
foundation, not a prerequisite for using the tool.

## Try the early prototype

Open [the standalone workbench demo](ui/Mathloom_workbench_demo.html) in a local
browser (download the HTML file if viewing on GitHub). It demonstrates three
fixed examples — line, parabola, accelerated Collatz — with adjustable values,
live plots, and optional mathematical detail. It is an independent UI
concept, not yet connected to the semantic kernel or a general graph editor.

The semantic kernel runs on Python 3.12, no external dependencies:

```sh
python3 -m unittest discover -s tests -v
node tests/test_ui_models.js
python3 -m mathloom.demo
python3 -m mathloom.observe_demo
python3 -m mathloom check examples/collatz.json
python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
```

The Collatz result should be 1. Exact rational inputs can use JSON strings
(e.g. `"3/2"`); see the line example and document format.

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
- [Initial document format](docs/DOCUMENT_FORMAT.md)
- [Implementation roadmap / FIRST THREAD](docs/ROADMAP.md)
- [Actual status and limits](docs/STATUS.md)
- [Raw test output](docs/TEST_RESULTS.txt)
- [Contributor and agent instructions](AGENTS.md)

## Current status

Early executable specification, not a production editor or theorem-proving
system. The prototype demonstrates typed exact computations, domain-aware
classification, checked carry replay, property observations scoped to a
finite run, and canonical graph interchange. Advanced science and mathematical
research capabilities are roadmap goals, not solved mathematical problems.

Public repository. License decision pending; publication alone does not grant
a reuse license.
