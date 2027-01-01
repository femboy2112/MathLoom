"""Versioned canonical typed diagram encoding, independent of presentation."""
from fractions import Fraction
from hashlib import sha256
import json
from .core import Q,NAT,ODD,CARRY,TRACE,PRIMITIVES
from .infer import Box,Term
from .graph import Diagram,Node

SCHEMA=1
PRIMITIVE_SET="mathloom.core.v0"
SORTS={Q,NAT,ODD,CARRY,TRACE}
MAX_BYTES=1_000_000
MAX_DEPTH=64

def _keys(obj,keys):
    if type(obj) is not dict or set(obj)!=set(keys):
        raise ValueError(f"expected keys {sorted(keys)}")

def _sorts(value):
    if type(value) is not dict or any(type(k) is not str or not k.isidentifier()
                                  or type(v) is not str or v not in SORTS
                                  for k,v in value.items()):
        raise ValueError("invalid port declarations")
    return dict(value)

def _encode(t):
    if t.kind=="constant":
        n=Fraction(t.value)
        return {"kind":"constant","sort":t.sort,"numerator":str(n.numerator),
                "denominator":str(n.denominator)}
    if t.kind=="input":
        return {"kind":"input","sort":t.sort,"name":t.value}
    if t.kind=="call":
        return {"kind":"call","sort":t.sort,"primitive":t.value,"args":[_encode(x) for x in t.args]}
    raise ValueError("unknown term kind")

def _integer_str(s):
    if type(s) is not str or not s or len(s)>1000 or not s.removeprefix("-").isascii() or not s.removeprefix("-").isdigit():
        raise ValueError("invalid exact integer encoding")
    n=int(s)
    if str(n)!=s:
        raise ValueError("noncanonical integer encoding")
    return n

def _decode(t,ports,depth=0):
    if depth>MAX_DEPTH or type(t) is not dict:
        raise ValueError("invalid or too-deep term")
    kind=t.get("kind")
    if kind=="constant":
        _keys(t,("kind","sort","numerator","denominator"))
        if t["sort"]!=Q: raise ValueError("constant sort mismatch")
        numerator,denominator=_integer_str(t["numerator"]),_integer_str(t["denominator"])
        if denominator<=0: raise ValueError("invalid denominator")
        x=Fraction(numerator,denominator)
        if (x.numerator,x.denominator)!=(numerator,denominator):
            raise ValueError("noncanonical rational encoding")
        return Term(Q,"constant",x)
    if kind=="input":
        _keys(t,("kind","sort","name"))
        if type(t["name"]) is not str or t["name"] not in ports or ports[t["name"]]!=t["sort"]:
            raise ValueError("input sort mismatch")
        return Term(t["sort"],"input",t["name"])
    if kind=="call":
        _keys(t,("kind","sort","primitive","args"))
        if type(t["primitive"]) is not str or t["primitive"] not in PRIMITIVES or type(t["args"]) is not list:
            raise ValueError("unknown primitive or invalid arguments")
        p=PRIMITIVES[t["primitive"]]
        if len(t["args"])!=len(p.inputs):
            raise ValueError("arity mismatch")
        args=tuple(_decode(x,ports,depth+1) for x in t["args"])
        if tuple(x.sort for x in args)!=p.inputs or t["sort"]!=p.output:
            raise ValueError("primitive sort mismatch")
        return Term(p.output,"call",p.id,args)
    raise ValueError("unknown term kind")

def encode(diagram):
    return {"schema":SCHEMA,"primitive_set":PRIMITIVE_SET,"inputs":dict(diagram.inputs),
            "nodes":[{"id":n.name,"box":{"id":n.box.id,"inputs":dict(n.box.inputs),
                                       "term":_encode(n.box.term)},
                      "wires":dict(n.wires)} for n in diagram.nodes],
            "output":diagram.output}

def decode(data):
    _keys(data,("schema","primitive_set","inputs","nodes","output"))
    if type(data["schema"]) is not int or data["schema"]!=SCHEMA or data["primitive_set"]!=PRIMITIVE_SET:
        raise ValueError("unsupported semantic document version")
    inputs=_sorts(data["inputs"])
    if type(data["nodes"]) is not list or type(data["output"]) is not str:
        raise ValueError("invalid nodes/output")
    nodes=[]
    for n in data["nodes"]:
        _keys(n,("id","box","wires"))
        if type(n["id"]) is not str or type(n["wires"]) is not dict or any(type(p) is not str or type(s) is not str for p,s in n["wires"].items()):
            raise ValueError("invalid node or wires")
        b=n["box"]
        _keys(b,("id","inputs","term"))
        if type(b["id"]) is not str or not b["id"]: raise ValueError("invalid box ID")
        ports=_sorts(b["inputs"])
        nodes.append(Node(n["id"],Box(b["id"],ports,_decode(b["term"],ports)),dict(n["wires"])))
    return Diagram(inputs,nodes,data["output"])

def dumps(diagram):
    return json.dumps(encode(diagram),sort_keys=True,separators=(",",":"),ensure_ascii=False)

def _no_duplicate(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError("duplicate document key")
        result[k]=v
    return result

def loads(text):
    if type(text) is not str or len(text.encode("utf-8"))>MAX_BYTES:
        raise ValueError("invalid document size")
    return decode(json.loads(text,object_pairs_hook=_no_duplicate))

def semantic_hash(diagram):
    """Hash of versioned typed document; not a mathematical equivalence oracle."""
    return sha256(dumps(diagram).encode("utf-8")).hexdigest()
