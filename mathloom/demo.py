from .core import Q, ODD, NAT, CARRY, TRACE
from .infer import compile_box
from .graph import Diagram,Node
def main():
    for source in ("x+y", "x*y", "3*x+2", "x*x-x*x+y", "x/(3-1)", "x/x-x/x", "abs(x)"):
        a=compile_box("custom",{"x":Q,"y":Q},source).analyze()
        print(f"{source:20} affine={a.affine:7} linear={a.linear:7} degree={str(a.degree):4} "
              f"dependencies={a.dependencies} obligations={a.obligations}")
    replay=compile_box("replay",{"n":ODD,"a":CARRY,"k":NAT},"collatz_replay(n,a,k)")
    result=compile_box("result",{"t":TRACE},"collatz_result(t)")
    diag=Diagram({"n":ODD,"a":CARRY,"k":NAT},
                 [Node("trace",replay,{"n":"n","a":"a","k":"k"}),Node("output",result,{"t":"trace"})],"output")
    for k in range(6): print(f"window={k}: {diag.run(n=7,a=(1,1,2,3,4),k=k)}")
if __name__=="__main__": main()
