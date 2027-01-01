# Initial canonical semantic document (v1, core.v0)

Implemented in mathloom/document.py. Format serializes the current limited
typed term and single-output acyclic graph fragment, independent of UI geometry.
It is an experimental but versioned interchange interface, not yet a full
production API or a proof certificate format.

Root: schema=1, primitive_set="mathloom.core.v0", inputs (named sort map),
ordered nodes (must already be in topological order), output (source ID).
Each node: id, box (id, named inputs, typed term), wires (input port → upstream
source ID). Source IDs are identifiers; "." is reserved for trace observations.

Terms:
- constant: kind, sort="Q", numerator and positive denominator canonical
  base-10 strings representing reduced rationals;
- input: kind, sort, name; must agree with box declarations;
- call: kind, sort, primitive ID, args; checked against the primitive set.

Compiler validates every declared sort, primitive, arity and output type,
graph edges and source identity. Document import never evaluates arbitrary
code. It currently limits input text and term depth; it is not a production
parser sandbox or a full resource-governed runtime.

Canonical output uses sorted mapping keys, compact JSON and exact fraction
encodings. Node order, box ID and document version are part of the hash.
SHA-256 identifies the encoded typed document, NOT mathematical equality
of distinct expressions. Visual layout is stored separately in a future
presentation document; adding layout fields to this schema is currently rejected.
This version's identity types are concrete; generic/refined algebraic types,
products, multi-output diagrams, hierarchical subgraphs, watch IR, frame
definitions, semantic dependency versions and explicit evaluation policies
are future versioned extensions. Do not silently mutate semantics.

Quickstart:
    python3 -m mathloom check examples/collatz.json
    python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
    python3 -m mathloom run examples/line.json --inputs '{"x":"2","m":"3/2","b":1}'

The CLI input/output protocol is a convenience for the prototype, not a
versioned cross-language exact-value representation.
