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
primitive signatures with concrete term sorts. Hierarchical graph definitions,
user-defined frames, and externally checked proof artifacts are future formats.

```sh
python3 -m mathloom check examples/collatz.json
python3 -m mathloom run examples/collatz.json --inputs '{"n":7,"a":[1,1,2,3,4],"k":5}'
python3 -m mathloom run examples/line.json --inputs '{"x":"2","m":"3/2","b":1}'
python3 -m mathloom run examples/division.json --inputs '{"a":"-13","b":"-5"}'
```

The CLI retains its bootstrap numeric output conventions. The HTTP workbench API
encodes mathematical integers and rationals as strings so JavaScript can retain
all digits. Workbench session files wrap the semantic document and store input
values, plot settings, watches, and layout alongside it.
