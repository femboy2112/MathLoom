import unittest
from fractions import Fraction
from mathloom.core import Q,NAT,ODD,CARRY,TRACE,PRIMITIVES,Trace
from mathloom.infer import compile_box
from mathloom.graph import Diagram,Node

class Semantics(unittest.TestCase):
    def box(self,s): return compile_box("custom", {"x":Q,"y":Q},s)
    def test_linear(self):
        b=self.box("3*x - 2*y")
        self.assertEqual(b.analyze().linear,"proved")
        self.assertEqual(b.run(x=7,y=2),17)
    def test_affine(self):
        a=self.box("x+1").analyze()
        self.assertEqual((a.affine,a.linear,a.degree),("proved","refuted",1))
    def test_nonlinear(self):
        a=self.box("x*y + 1").analyze()
        self.assertEqual((a.affine,a.linear,a.degree),("refuted","refuted",2))
    def test_cancellation(self):
        a=self.box("x*x - x*x + y").analyze()
        self.assertEqual((a.linear,a.dependencies),("proved",("y",)))
    def test_zero(self):
        a=self.box("x-x").analyze()
        self.assertEqual((a.linear,a.constant,a.dependencies),("proved","proved",()))
    def test_constant_divisor(self):
        b=self.box("x/(3-1)")
        self.assertEqual(b.analyze().linear,"proved")
        self.assertEqual(b.run(x=1,y=0),Fraction(1,2))
    def test_partial_not_elided(self):
        b=self.box("x/x - x/x")
        self.assertEqual(b.analyze().linear,"unknown")
        self.assertTrue(b.analyze().obligations)
        with self.assertRaises(ValueError): b.run(x=0,y=0)
    def test_impossible_domain(self):
        self.assertIn("unsatisfiable",self.box("x/(y-y)").analyze().obligations[0])
    def test_opaque(self):
        self.assertEqual(self.box("abs(x)").analyze().linear,"unknown")
    def test_reject_bad_syntax(self):
        with self.assertRaises(ValueError): self.box("__import__('os')")
    def test_type_error(self):
        with self.assertRaises(TypeError): compile_box("bad",{"n":NAT},"n+1")
    def test_collatz_validation(self):
        replay=PRIMITIVES["collatz_replay"]
        self.assertEqual(replay.run(7,(1,1,2,3,4),5),Trace((7,11,17,13,5,1),(1,1,2,3,4)))
        with self.assertRaises(ValueError): replay.run(7,(2,),1)
        with self.assertRaises(ValueError): replay.run(7,(1,),2)
    def test_replay_holdout(self):
        r=PRIMITIVES["collatz_replay"]
        t=PRIMITIVES["collatz_trace"]
        for seed in range(101,1000,2):
            for k in (0,1,3,12,30):
                expect=t.run(seed,k)
                self.assertEqual(r.run(seed,expect.carries,k),expect)
    def test_graph(self):
        a=compile_box("trace",{"n":ODD,"a":CARRY,"k":NAT},"collatz_replay(n,a,k)")
        b=compile_box("last",{"t":TRACE},"collatz_result(t)")
        d=Diagram({"n":ODD,"a":CARRY,"k":NAT},
                  [Node("t",a,{"n":"n","a":"a","k":"k"}),Node("last",b,{"t":"t"})],"last")
        self.assertEqual(d.run(n=7,a=(1,1,2,3,4),k=4),5)
    def test_wrong_wire(self):
        b=compile_box("last",{"t":TRACE},"collatz_result(t)")
        with self.assertRaises(TypeError):
            Diagram({"n":ODD},[Node("out",b,{"t":"n"})],"out")
    def test_no_cycle(self):
        b=self.box("x+y")
        with self.assertRaises(ValueError):
            Diagram({"x":Q},[Node("z",b,{"x":"x","y":"z"})],"z")

if __name__=="__main__": unittest.main()
