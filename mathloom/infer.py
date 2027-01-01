"""Typed expression IR and conservative exact polynomial analysis over Q."""
import ast
from dataclasses import dataclass
from fractions import Fraction
from .core import Q, PRIMITIVES, valid

@dataclass(frozen=True)
class Term:
    sort: str
    kind: str
    value: object
    args: tuple = ()

def parse(source, inputs):
    if len(source) > 4000:
        raise ValueError("expression too long for prototype")
    root = ast.parse(source, mode="eval").body
    binary = {ast.Add:"add", ast.Sub:"sub", ast.Mult:"mul", ast.Div:"div"}

    def call(name, args):
        if name not in PRIMITIVES:
            raise ValueError(f"unknown primitive: {name}")
        p = PRIMITIVES[name]
        if tuple(a.sort for a in args) != p.inputs:
            raise TypeError(f"{name}: expected {p.inputs}, got {tuple(a.sort for a in args)}")
        return Term(p.output, "call", name, tuple(args))

    def walk(n):
        if isinstance(n, ast.Constant) and type(n.value) is int:
            return Term(Q, "constant", Fraction(n.value))
        if isinstance(n, ast.Name) and n.id in inputs:
            return Term(inputs[n.id], "input", n.id)
        if isinstance(n, ast.BinOp) and type(n.op) in binary:
            return call(binary[type(n.op)], [walk(n.left),walk(n.right)])
        if isinstance(n, ast.UnaryOp) and type(n.op) is ast.USub:
            return call("neg", [walk(n.operand)])
        if isinstance(n, ast.Call) and isinstance(n.func,ast.Name) and not n.keywords:
            return call(n.func.id,[walk(a) for a in n.args])
        raise ValueError(f"unsupported syntax: {type(n).__name__}")
    return walk(root)

def evaluate(t, values):
    if t.kind == "constant":
        return t.value
    if t.kind == "input":
        v = values[t.value]
        if not valid(t.sort,v):
            raise TypeError(f"{t.value}: expected {t.sort}")
        return v
    return PRIMITIVES[t.value].run(*(evaluate(a,values) for a in t.args))

# Sparse polynomials in ordered indeterminates; exact coefficients.
def clean(p): return {m:c for m,c in p.items() if c}

def add(p,q,sign=1):
    out = dict(p)
    for m,c in q.items():
        out[m] = out.get(m,Fraction(0))+sign*c
    return clean(out)

def mul(p,q):
    out = {}
    if len(p)*len(q) > 20000:
        raise OverflowError("polynomial work budget")
    for a,x in p.items():
        for b,y in q.items():
            m = tuple(i+j for i,j in zip(a,b))
            out[m] = out.get(m,Fraction(0))+x*y
    return clean(out)

@dataclass
class Analysis:
    sort: str
    obligations: tuple[str,...]
    polynomial: dict | None
    degree: int | None
    affine: str
    linear: str
    constant: str
    dependencies: tuple[str,...] | None
    rationale: str

def characterize(t, inputs):
    names = tuple(inputs)
    zero = (0,)*len(names)
    def rec(node):
        if node.kind == "constant":
            return clean({zero:node.value}), []
        if node.kind == "input":
            if node.sort != Q: return None,[]
            monomial = tuple(int(n==node.value) for n in names)
            return {monomial:Fraction(1)},[]
        p = PRIMITIVES[node.value]
        children = [rec(a) for a in node.args]
        polys = [a for a,_ in children]
        obligations = [x for _,xs in children for x in xs]
        if p.transfer == "div":
            if polys[1] is None or any(m != zero for m in polys[1]):
                obligations.append("denominator nonzero")
                return None,obligations
            c = polys[1].get(zero,Fraction(0))
            if c == 0:
                return None,obligations+["unsatisfiable: denominator identically zero"]
            return (None if polys[0] is None else
                    clean({m:v/c for m,v in polys[0].items()})),obligations
        if p.domain != "total":
            obligations.append(f"{p.id}: {p.domain}")
        if any(x is None for x in polys):
            return None,obligations
        a = polys[0] if polys else {}
        b = polys[1] if len(polys)>1 else {}
        try:
            if p.transfer == "id": return a,obligations
            if p.transfer == "add": return add(a,b),obligations
            if p.transfer == "sub": return add(a,b,-1),obligations
            if p.transfer == "neg": return clean({m:-c for m,c in a.items()}),obligations
            if p.transfer == "mul": return mul(a,b),obligations
        except OverflowError:
            pass
        return None,obligations

    poly, obs = rec(t)
    # These are morphism claims on the full rational vector-space domain.
    if poly is None or obs or t.sort != Q or any(s!=Q for s in inputs.values()):
        return Analysis(t.sort,tuple(obs),poly,None,"unknown","unknown","unknown",None,
                        "no full-domain polynomial certificate; preserve obligations")
    degree = max((sum(m) for m in poly),default=0)
    deps = tuple(n for i,n in enumerate(names) if any(m[i]>0 for m in poly))
    yesno = lambda x: "proved" if x else "refuted"
    return Analysis(Q,(),poly,degree,yesno(degree<=1),
                    yesno(degree<=1 and poly.get(zero,0)==0),
                    yesno(degree==0),deps,
                    "exact sparse polynomial normalization over Q; zero polynomial degree convention 0")

@dataclass(frozen=True)
class Box:
    id: str
    inputs: dict
    term: Term
    def run(self, **values):
        if set(values) != set(self.inputs) or not all(valid(t,values[n]) for n,t in self.inputs.items()):
            raise TypeError("box input contract violated")
        return evaluate(self.term, values)
    @property
    def output(self): return self.term.sort
    def analyze(self): return characterize(self.term,self.inputs)

def compile_box(id, inputs, source):
    return Box(id,dict(inputs),parse(source,inputs))
