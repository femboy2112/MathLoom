from .core import ODD,NAT,CARRY,TRACE
from .infer import compile_box
from .graph import Diagram,Node
from .observe import compile_watches, run_observed

def main():
    replay=compile_box("replay",{"n":ODD,"a":CARRY,"k":NAT},"collatz_replay(n,a,k)")
    last=compile_box("last",{"t":TRACE},"collatz_result(t)")
    d=Diagram({"n":ODD,"a":CARRY,"k":NAT},[
        Node("trace",replay,{"n":"n","a":"a","k":"k"}),
        Node("output",last,{"t":"trace"})],"output")
    run = run_observed(d, compile_watches(d), n=7, a=(1,1,2,3,4), k=5)
    print(f"status={run.status} result={run.result} events={len(run.events)}")
    for finding in run.findings:
        print(f"{finding.label:34} {finding.verdict.value:15} {finding.explanation}")
        witness = finding.first_counterexample
        if witness is not None:
            print(f"  {witness.event.key} raw={witness.event.value} transported={witness.transported}")
    for dependency in run.dependencies:
        print(f"{dependency.rule_id} {dependency.status} ({len(dependency.checks)} events)")
if __name__=="__main__": main()
