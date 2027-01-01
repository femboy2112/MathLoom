import unittest
from mathloom.core import ODD,NAT,CARRY,TRACE,Q
from mathloom.infer import compile_box
from mathloom.graph import Diagram,Node
from mathloom.observe import Watch,Frame,Verdict,run_observed

def collatz_diagram():
    a=compile_box("replay",{"n":ODD,"a":CARRY,"k":NAT},"collatz_replay(n,a,k)")
    b=compile_box("result",{"t":TRACE},"collatz_result(t)")
    return Diagram({"n":ODD,"a":CARRY,"k":NAT},[Node("trace",a,{"n":"n","a":"a","k":"k"}),
                          Node("output",b,{"t":"trace"})],"output")

class Observations(unittest.TestCase):
    def run_example(self, watches,k=5,a=(1,1,2,3,4)):
        return run_observed(collatz_diagram(),watches,n=7,a=a,k=k)
    def test_verdicts_and_witnesses(self):
        r=self.run_example([
            Watch("positive","trace.state",lambda x:x>0),
            Watch("strict_descent","trace.transition",lambda t:t[1]<t[0]),
            Watch("terminal_one","trace.state",lambda x:x==1,quantifier="terminal"),
            Watch("missing","not_a_source",lambda x:True),
        ])
        self.assertTrue(r.halted_normally)
        self.assertEqual(r.result,1)
        self.assertEqual([f.verdict for f in r.findings],
            [Verdict.VERIFIED,Verdict.DID_NOT_HOLD,Verdict.VERIFIED,Verdict.INDETERMINATE])
        fs=r.findings[1]
        self.assertEqual(next(e.event.index for e in fs.evidence if e.result is False),1)
    def test_frame_raw_and_transported(self):
        m3=Frame("mod3","quotient",lambda n:n%3)
        r=self.run_example([Watch("nonzero","trace.state",lambda x:x!=0,m3)])
        f=r.findings[0]
        self.assertIs(f.verdict,Verdict.VERIFIED)
        self.assertEqual(f.frame_kind,"quotient")
        self.assertEqual((f.evidence[0].event.value,f.evidence[0].transported),(7,1))
    def test_cross_property_parity_residue(self):
        parity_residue=Frame("carry parity / ternary residue","observable",
                             lambda t:(t[2]%2,t[1]%3))
        r=self.run_example([
            Watch("carry_identity","trace.transition",lambda t:3*t[0]+1==2**t[2]*t[1]),
            Watch("parity_residue","trace.transition",lambda p:p[1]==(1 if p[0]==0 else 2),parity_residue),
            Watch("mutated_parity_residue","trace.transition",lambda p:p[1]==(2 if p[0]==0 else 1),parity_residue),
        ])
        self.assertEqual([f.verdict for f in r.findings],
            [Verdict.VERIFIED,Verdict.VERIFIED,Verdict.DID_NOT_HOLD])
    def test_source_collision_rejected(self):
        with self.assertRaises(ValueError):
            Diagram({"trace.state":Q},[],"trace.state")
    def test_window_changes_terminal(self):
        w=Watch("one","trace.state",lambda x:x==1,quantifier="terminal")
        self.assertIs(self.run_example([w],k=4).findings[0].verdict,Verdict.DID_NOT_HOLD)
        self.assertIs(self.run_example([w],k=5).findings[0].verdict,Verdict.VERIFIED)
    def test_zero_window_not_vacuous(self):
        r=self.run_example([Watch("decreases","trace.transition",lambda t:t[1]<t[0])],k=0)
        self.assertIs(r.findings[0].verdict,Verdict.INDETERMINATE)
    def test_abort_preserves_counterexample_not_success(self):
        r=self.run_example([
            Watch("seed_positive","n",lambda n:n>0),
            Watch("seed_zero","n",lambda n:n==0),
            Watch("terminal","n",lambda n:n==7,quantifier="terminal"),
        ],k=1,a=(2,))
        self.assertFalse(r.halted_normally)
        self.assertEqual([f.verdict for f in r.findings],
            [Verdict.INDETERMINATE,Verdict.DID_NOT_HOLD,Verdict.INDETERMINATE])
    def test_observer_failure_does_not_change_math(self):
        bad=Frame("broken","observable",lambda x:1/0)
        r=self.run_example([Watch("broken","trace.state",lambda x:True,bad)])
        self.assertEqual(r.result,1)
        self.assertIs(r.findings[0].verdict,Verdict.INDETERMINATE)
        self.assertTrue(r.findings[0].evidence[0].note)
    def test_inconclusive(self):
        r=self.run_example([Watch("unknown","trace.state",lambda x:None)])
        self.assertIs(r.findings[0].verdict,Verdict.INDETERMINATE)
    def test_duplicate_ids(self):
        w=Watch("one","n",lambda x:True)
        with self.assertRaises(ValueError): self.run_example([w,w])
    def test_nonboolean_observation(self):
        r=self.run_example([Watch("bad","trace.state",lambda x:1)])
        self.assertIs(r.findings[0].verdict,Verdict.INDETERMINATE)
    def test_no_implicit_graph_change(self):
        d=collatz_diagram()
        raw=d.run(n=7,a=(1,1,2,3,4),k=5)
        watched=self.run_example([Watch("false","trace.state",lambda x:False)])
        self.assertEqual(raw,watched.result)

if __name__=="__main__": unittest.main()
