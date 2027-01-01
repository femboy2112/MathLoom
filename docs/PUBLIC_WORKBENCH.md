# Public workbench — product and usability architecture

## North star

Mathloom is an original visual mathematics instrument for curious people,
learners, hobbyists, engineers, scientists, and mathematical researchers. It
must not require prior knowledge of category theory, formal notation or coding.
It must also never prevent a skilled user from accessing exact semantics,
arbitrary custom operations, numerical methods and research-level mathematical
objects.

Use familiar node-and-wire dataflow grammar with an original visual design;
do not reproduce a proprietary application's interface. Category theory is
under the hood, not a prerequisite for using the workbench.

### Interaction principle: one document, progressive disclosure

The same diagram has multiple synchronized lenses, not distinct beginner and
professional languages:

- **Explore:** conversational operation names, visual effects, controls,
  immediate results, diagrams and error explanations. Click to inspect a box.
- **Construct:** palette/search, drag/tap to add nodes, typed connectors, live
  equation editor, input/parameter controls, subgraphs and multiple linked views.
- **Inspect:** mathematical signatures, exact values and precision, domain
  conditions, assumptions, reference frames, runtime history and property ledger.
- **Research:** custom morphism contracts, formal proof obligations, coordinate/
  basis choices, numerical backends, method comparisons, notebooks/export,
  library authoring and optional Nous/Lean integrations.

Users may mix all lenses at any time; a novice can inspect a contract and a
researcher can hide it. Never force users to choose an identity or skill level.
An expression typed by a novice and the same expression entered by an expert
compile to the same semantic IR.

## Visual affordances

- A wire carries a value or object. Hover/focus/tap exposes name, type, units,
  shape, latest value and history. Distinguish data, parameters, state, proof
  witnesses and diagnostics by redundant style, labels and patterns, not color alone.
- Nodes look like operations: recognizable names, readable input/output
  anchors, real error feedback, visible current result. User-authored form
  appears as an expandable expression, not an opaque black box.
- Graph selection, equation selection and plot selection stay synchronized;
  select a term or trajectory event to see its generating computation.
- Drag sliders, type an exact number, move a point, shift a boundary or
  rotate a declared frame; changes propagate in real time when feasible.
- Use a visible play/pause, timeline scrubber, single-step, reset and history;
  don't silently reinterpret an animation as a proof.
- Easy subgraph encapsulation, semantic zoom and minimap for large diagrams.
- Palette/search supports common-language queries (e.g., "multiply",
  "what happens if I double this?", or "smooth a signal") and progressively
  exposes assumptions, definitions and alternatives.
- Tooltips and errors say what went wrong and what can be changed, not simply
  "type mismatch." A forbidden implicit coercion may offer an explicit
  conversion node that preserves its own visible contract.
- Plot types include real functions, parametric/implicit curves, discrete
  trajectories, vectors, matrices, complex-plane representations, surfaces,
  fields, time-series and spectra. Support multiple linked plots. Every view
  records axes, domain, units, basis, scale and rendering precision.

## Audience vertical slices

| User goal | Default experience | Deeper layer available |
|---|---|---|
| Learn addition, fractions, linear equations | concrete examples, sliders, immediate values and simple plots | exact arithmetic, function signature and symbolic form |
| Explore a school-level parabola | drag parameters, see vertex and curve change | derivative, degeneracy, roots and domain |
| Hobbyist investigating Collatz | odd seed and step window, integer trajectory and carry history | exact recurrence, dyadic/ternary observables and scoped evidence |
| Engineer working with signals or physical data | import series, apply filters and transformations, visualize outputs | units, sampling rates, convolution conventions, frequency response and uncertainty |
| Researcher investigating a PDE | construct domain, initial and boundary data, choose a solver, inspect fields | discretization, stability and convergence assumptions, residuals, precision, solver comparisons |
| Mathematical physics research | manipulate operators, states, geometry and symbolic diagrams | structure restrictions, coordinates, invariance conditions and checked proof obligations |

The final rows describe future capabilities, not currently supported solvers or
claims that the platform will solve Navier–Stokes or ER=EPR. The software should
support user-described models and experiments without silently claiming physical
validity, proof of an open problem or interpretation-independent results.

## Real-time computation without false confidence

- Graph IR is canonical and independent of layout and presentation.
- Incremental invalidation: recompute only dirty descendants; cache by semantic
  versions and inputs; cancel superseded numerical previews.
- Fast preview vs exact result explicitly marked; preview cannot silently
  overwrite an exact result or a proof certificate.
- For expensive operations: immediately acknowledge change, display pending/
  partial progress, keep last valid output labeled as prior, expose pause/cancel,
  then commit result if it matches the current input version.
- Bound energy, memory, CPU and solver effort; optional local/native workers and
  sandboxed custom computations. No arbitrary code execution in a basic formula
  field.
- Resource exhaustion, mathematical undefinedness, unsupported evaluator,
  solver nonconvergence and proof indeterminacy get different readable statuses.
- Preserve full provenance from execution config through results and property
  watches. Finite tests and numerical residuals are not universal proofs.

## Public product requirements

- Load directly into a useful example, with a "try changing this" action rather
  than a tutorial wall. Start with a blank graph only when requested.
- No mandatory account for local/offline foundational work; shareable
  deterministic graph files, import/export and autosave with undo/redo,
  robust recovery, and visible privacy handling for sensitive datasets.
- Desktop: graph center, contextual values/inspector, approachable palette,
  live plots with adjustable panes. Mobile: large touch targets, one-handed
  essentials near the active plot, collapsible complexity, explicit tap-to-wire,
  no required precision dragging, pan/zoom and accessible equivalent list view.
- Keyboard and screen reader affordances for creating/selecting/navigating
  nodes, editing values and connecting ports. Tab order and focus states matter;
  color-independent status and wire meaning; textual plot equivalents and
  reduced-motion controls. Test with actual assistive technology.
- A novice needs examples, not abstract category vocabulary; a professional
  needs reproducible numeric/analytic computation, not an inaccessible expert
  mode. Both can learn by manipulating, predicting, seeing results and inspecting
  explanations applied to the same underlying object.

## Milestones and acceptance

1. **Playground**: basic arithmetic/linear/quadratic/sequence diagrams, adjustable
   values, instantaneous visible outputs, linked plots, keyboard accessible.
   A first-time tester should independently change slope, identify a result and
   reset without a written tutorial. Measure task completion and confusion;
   do not assume visual design alone proves usability.
2. **Editor MVP**: freely add/remove/connect nodes, search palette, formula
   authoring, pan/zoom, group, undo/redo, saved graph with reload and sharing.
   Beginner builds a line from blank; engineer composes a reproducible
   exact/numeric example; bad wire rejected with repair suggestion.
3. **Semantic observatory**: full watch authoring, frames, timeline, evidence
   and visual inspector connected to actual kernel. UI shows finite/universal
   scope, assumptions, counterexamples and unknown status explicitly.
4. **Professional workbench**: performance/precision controls, dataset and
   units/shape validation, scientific visualization, custom trusted plugins,
   script/export interfaces, versioned project artifacts and solver diagnostics.
5. **Research workbench**: symbolic algebra, advanced numerical operators,
   proof integrations and collaborative graph exploration; contextual conjecture
   generation remains separate from established truth.

Acceptance testing includes novice usability sessions without priming, users
from technical fields, mathematically sophisticated hostile cases, keyboard-only
use, screen readers, contrast, mobile touch, failure recovery, slow computations,
and verification that displayed equations and values correspond to the actual
semantic graph. No persona-based gate restricts access to functionality.

## FIRST THREAD local workbench

Start the workbench with `python3 -m mathloom.workbench`. The same document
powers the diagram, exact values, sampled plots, and inspector. The palette
uses the kernel catalog. A click, tap, or keyboard activation can select a
source output and connect it to a compatible input. Explicit converters remain
visible in the diagram. Undo and redo cover edits. Save includes exact input
text, layout, and watch settings. Inspect can export only the canonical IR.

Formula blocks compile restricted arithmetic and registered calls to typed
terms. They support editing and inspection of the nested expression. The
workbench runs each complete diagram with a cooperative budget and supersedes
results when values change. It marks the previous exact result stale while
edits are pending or the new run has failed.

Desktop and 390-pixel touch browser flows cover creating and editing a line,
parameter changes, typed wire refusal and repair, saved-file round trips,
Collatz trajectory and carry, and finite evidence inspection. These are
functional tests. Newcomer task observation and assistive-technology sessions
remain release gates.

## WEFT reusable boxes

Select consecutive operations and group them with a name. The resulting box
shows its typed inputs, their bindings, and its named results. Open it to
inspect the body and follow the breadcrumb back to its caller. Group and
ungroup show the corresponding operation paths. Ungroup refuses to dissolve
a watched boundary until its watch is rebound or removed.

Keep a box in the local library or export its pinned definition with its
dependencies. Each instance can bind different inputs. Revising a directly
contained operation publishes a new definition version for that instance with
the same typed interface. Placement, wiring, and full-DAG editing within a
shared definition are further editor work.

Inspect shows live nested event paths and the final ledger. A disconnected
stream retains open-scope observations and the previous exact result. The
**Transform a point** example offers exact matrix cells, a JSON disclosure,
a Cartesian drawing, textual coordinates, and a finite squared-length watch.
The browser checks and remaining human tasks are in WEFT_CHECKPOINTS.md and
WEFT_USABILITY.md.

## Standalone bootstrap concept

The standalone HTML demo is a design/interaction concept, with three fixed
templates (line, parabola, accelerated Collatz), editable inputs, original
node-wire visuals, live Canvas plot, selectable nodes, and an Explore/Inspect
detail toggle. It is intentionally independent of the Python semantic kernel
for this early UI experiment. Its JavaScript computes basic real-valued previews
and exact BigInt Collatz carry reconstruction. It is not a general graph editor:
no arbitrary nodes/wires/custom forms, persistence, solver suite or generic proof
interface. Production UI should consume the versioned semantic IR and actual
processor evidence, not hard-code property labels per template.

The included Node test continues to exercise the concept's computation model.
The separate Chromium suite targets the integrated workbench.
