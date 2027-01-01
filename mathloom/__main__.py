"""Small local document CLI, not a service or arbitrary code runner."""
import argparse,json
from fractions import Fraction
from pathlib import Path
from .core import Q,CARRY,TRACE,Trace
from .document import loads,semantic_hash

def _output(x):
    if isinstance(x,Fraction): return str(x)
    if isinstance(x,Trace): return {"states":x.states,"carries":x.carries}
    return x

def _convert(sort,value):
    if sort==CARRY and isinstance(value,list): return tuple(value)
    if sort==Q and type(value) in (int,str): return Fraction(value)
    if sort==TRACE: raise ValueError("trace source input not supported by this CLI")
    return value

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command",choices=("check","run"))
    ap.add_argument("document",type=Path)
    ap.add_argument("--inputs",default="{}",help="JSON named input object; rational strings allow exact fractions")
    args=ap.parse_args()
    try:
        diagram=loads(args.document.read_text(encoding="utf-8"))
        if args.command=="check":
            result={"semantic_hash":semantic_hash(diagram),"inputs":diagram.inputs,"output":diagram.output_sort,
                    "nodes":len(diagram.nodes)}
        else:
            raw=json.loads(args.inputs)
            if type(raw) is not dict or set(raw)!=set(diagram.inputs):
                raise ValueError("input keys must match diagram ports")
            result={"result":_output(diagram.run(**{k:_convert(diagram.inputs[k],v) for k,v in raw.items()}))}
        print(json.dumps(result,ensure_ascii=False))
    except (ValueError,TypeError,KeyError,ArithmeticError,OSError) as e:
        ap.exit(2,f"Mathloom: {e}\n")
if __name__=="__main__":main()
