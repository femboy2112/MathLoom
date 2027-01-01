"""Deterministic, independently constructed review holdouts."""
import random
from fractions import Fraction
import unittest

from mathloom.core import PRIMITIVES,Q
from mathloom.graph import Diagram,Node
from mathloom.infer import compile_box

class FirstThreadHoldouts(unittest.TestCase):
    def test_signed_division_euclidean_identity(self):
        rng=random.Random(1701)
        for _ in range(2000):
            a=rng.randrange(-10**40,10**40)
            b=rng.randrange(-100000,100001) or 1
            q,r=PRIMITIVES["int_divmod"].run(a,b)
            self.assertEqual(a,b*q+r)
            self.assertTrue(0<=r<abs(b))

    def test_carry_replay_against_division_loop(self):
        rng=random.Random(1702)
        for _ in range(1000):
            seed=rng.randrange(1,10**9)|1
            k=rng.randrange(0,21)
            x=seed; states=[x]; carries=[]
            for _ in range(k):
                y=3*x+1;a=0
                while y%2==0:
                    y//=2;a+=1
                x=y;states.append(x);carries.append(a)
            got=PRIMITIVES["collatz_replay"].run(seed,tuple(carries),k)
            self.assertEqual(got.states,tuple(states))
            self.assertEqual(got.carries,tuple(carries))

    def test_cancelled_factor_not_total(self):
        box=compile_box("cancelled_factor",{"x":Q},"(x*x-1)/(x-1)")
        graph=Diagram({"x":Q},[Node("value",box,{"x":"x"})],"value")
        a=graph.analyze()
        self.assertEqual(a.domain_status,"conditional")
        self.assertEqual(a.conditional_polynomial,{(1,):Fraction(1),(0,):Fraction(1)})
        self.assertEqual(a.linear,"unknown")
        self.assertEqual(graph.run(x=Fraction(2)),3)
        with self.assertRaises(ValueError):
            graph.run(x=Fraction(1))

if __name__=="__main__":unittest.main()
