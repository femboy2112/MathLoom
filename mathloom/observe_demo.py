from .core import ODD,NAT,CARRY,TRACE
from .infer import compile_box
from .graph import Diagram,Node
from .observe import Watch,Frame,run_observed

def main():
    replay=compile_box("replay",{"n":ODD,"a":CARRY,"k":NAT},"collatz_replay(n,a,k)")
    last=compile_box("last",{"t":TRACE},"collatz_result(t)")
    d=Diagram({"n":ODD,"a":CARRY,"k":NAT},[
        Node("trace",replay,{"n":"n","a":"a","k":"k"}),
        Node("output",last,{"t":"trace"})],"output")
    m3=Frame("mod3","quotient",lambda n:n%3)
    parity_residue=Frame("carry parity / ternary residue","observable",lambda t:(t[2]%2,t[1]%3))
    watches=[
        Watch("positive odd","trace.state",lambda n:n>0 and n%2==1),
        Watch("strict chronological descent","trace.transition",lambda t:t[1]<t[0]),
        Watch("ternary nonzero","trace.state",lambda r:r!=0,m3),
        Watch("exact carry identity","trace.transition",lambda t:3*t[0]+1==2**t[2]*t[1]),
        Watch("carry parity / ternary residue compatibility","trace.transition",
              lambda p:p[1]==(1 if p[0]==0 else 2),parity_residue),
        Watch("terminal 1","trace.state",lambda n:n==1,quantifier="terminal"),
        Watch("unobserved spectral property","trace.spectrum",lambda s:None),
    ]
    r=run_observed(d,watches,n=7,a=(1,1,2,3,4),k=5)
    print(f"halted={r.halted_normally}; result={r.result}; events={len(r.events)}")
    for f in r.findings:
        print(f"{f.watch_id:48} {f.verdict.value:15} {f.explanation}")
        for e in f.evidence:
            if e.result is False and f.quantifier=="all":
                print(f"  witness index={e.event.index}: raw={e.event.value}, frame={e.transported}")
                break
if __name__=="__main__": main()
