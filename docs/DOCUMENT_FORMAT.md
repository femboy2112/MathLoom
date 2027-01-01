# Canonical semantic documents

`mathloom.document` serializes typed, acyclic diagrams independently of UI
geometry. Every node executes in document order, including nodes that feed no
named result. This preserves the domain obligations and effects of the entire
diagram.

## Bootstrap v1

The root uses `schema=1`, `primitive_set="mathloom.core.v0"`, inputs (named sort map),
ordered nodes (must already be in topological order), output (source ID).
Each node stores an ID, a box with its own ID, named inputs and typed term, and
wires from input ports to upstream source IDs. Source IDs are identifiers.
The `.` separator is reserved for trace observations.

Terms:
- constant: kind, sort="Q", numerator and positive denominator canonical
  base-10 strings representing reduced rationals;
- input: kind, sort, name; must agree with box declarations;
- call: kind, sort, primitive ID, args; checked against the primitive set.

## FIRST THREAD v2

V2 uses `schema=2` and `primitive_set="mathloom.core.v1"`. It keeps the same
root and node fields and adds these forms.

| Feature | Encoding |
|---|---|
| Atomic sorts | `Q`, `Int`, `Nat`, `PositiveNat`, `OddPositive`, `Bool`, `CarrySeq`, `CollatzTrace` |
| Product sort | `{"product":["Int","Nat"]}` |
| Sequence sort | `{"sequence":"Q"}` with a recursively valid element sort |
| Integer and Boolean constants | `{"kind":"constant","sort":"Int","value":"-13"}` or `{"kind":"constant","sort":"Bool","value":true}` |
| Multiple named results | Root `"output":{"quotient":"q","remainder":"r"}` refers to existing sources |
| Product value transport | A single product-valued wire. `first` and `second` explicitly project its components |

A primitive call resolves the exact input signature against the selected
primitive set. Domain conditions and information-loss effects come from its
trusted contract. A document supplies no executable implementation or fabricated
effect metadata. The decoder checks declared sorts, arity, graph order, and
wire types. Semantic JSON rejects layout and unused fields.

V1 still round-trips in its original canonical encoding. `document.migrate`
explicitly lifts a v1 graph to v2 with the same terms, execution order, and
single result. The canonical bytes and versioned digest change. `examples/division.json`
uses v2 structured and named results.

Canonical output uses sorted mapping keys, compact JSON and exact fraction
encodings. Node order, box ID and document version are part of the hash.
SHA-256 identifies the encoded typed document. An equality proof requires a
mathematical argument with its domain and assumptions. V2 contains generic
primitive signatures with concrete term sorts.

## WEFT v3

V3 uses `schema=3` and `primitive_set="mathloom.core.v1"` with a `definitions`
array in addition to `inputs`, ordered `nodes`, and `output`. A definition
contains `id`, positive `version`, `sha256`, named typed `inputs`, local DAG
`nodes`, and named `outputs`. Each output maps its port to `{sort, source}`.

An instance is `{id, module, wires}`. Its `module` reference pins the
definition `{id, version, sha256}`. The instance gives each internal evaluation
its own path and argument bindings. An ordinary source is an identifier.
A module output reference is `{"node":"instance","port":"result"}`. Several
ports can be wired to different consumers without assembling an implicit tuple.
An output port whose declared type is a product still carries that whole product.

The root result is either `{"single":source}` or `{"named":{label:source}}`.
A scalar result can come directly from a named module port. A one-entry named
result retains its name and object shape.

The definition digest hashes the canonical JSON object with `format` set to
`mathloom.module.v1`, the primitive set, and the definition except its own
`sha256` field. Child references include their pinned digests. Registry order
does not affect canonical bytes. Duplicate identities, stale pins, missing
definitions, dependency cycles, forward wires and inconsistent port types are
rejected. The decoder bounds module depth, expanded nodes and expanded work,
including when a short document repeatedly references a larger definition.

`document.migrate(diagram, schema=3)` preserves the old diagram, order, types and
scalar or named result shape in a new encoding. Loading and writing v1/v2 as
their original versions keeps their canonical bytes and hashes. Layout, watch
settings and friendly names remain workspace metadata.

Portable box bundles use `kind="mathloom-box-library"`, `schema=1`, a pinned
`root` reference, and its exact transitive `definitions` set. Import validates
the bundle before joining registries. Two versions of one identity can coexist.
Publishing a revised body with the same typed interface pins the selected
instance to a new version. Other instances keep their previous definitions.

Grouping uses a consecutive execution interval. It binds incoming wires to
explicit inputs and exposes outward and unused leaf results as named outputs.
Ungrouping expands that body at the original instance position. Both return a
schema 1 mapping with old and new path prefixes, plus introduced or removed
boundaries. Scope and event comparisons use this mapping. Adapter events and
closures introduced at the module boundary remain identifiable in the ledger.

```sh
python3 -m mathloom check examples/collatz.json
python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
python3 -m mathloom run examples/line.json --inputs '{"x":"2","m":"3/2","b":1}'
python3 -m mathloom run examples/division.json --inputs '{"a":"-13","b":"-5"}'
python3 -m mathloom run examples/weft_line.json --inputs '{"x":"2","m":"3/2","b":"1"}'
python3 -m mathloom run examples/weft_collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
python3 -m mathloom run examples/weft_plane.json --inputs '{"x":"3/2","y":"2","matrix":[["0","-1"],["1","0"]]}'
```

The CLI retains its bootstrap numeric output conventions. The HTTP workbench API
encodes mathematical integers and rationals as strings so JavaScript can retain
all digits. Workbench session files wrap the semantic document and store input
values, plot settings, watches, and layout alongside it.
