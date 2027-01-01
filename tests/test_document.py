import unittest,json
from mathloom.core import Q,NAT,ODD,CARRY,TRACE
from mathloom.infer import compile_box
from mathloom.graph import Diagram,Node
from mathloom.document import SCHEMA,dumps,loads,encode,decode,semantic_hash

def scalar(source="2*x+1"):
    b=compile_box("affine",{"x":Q},source)
    return Diagram({"input":Q},[Node("output",b,{"x":"input"})],"output")

class Documents(unittest.TestCase):
    def test_roundtrip(self):
        d=scalar()
        restored=loads(dumps(d))
        self.assertEqual(restored.run(input=7),15)
        self.assertEqual(dumps(d),dumps(restored))
        self.assertEqual(semantic_hash(d),semantic_hash(restored))
    def test_spacing_not_semantic(self):
        self.assertEqual(semantic_hash(scalar()),semantic_hash(scalar(" 2*x+1 ".strip())))
        self.assertEqual(semantic_hash(scalar()),semantic_hash(scalar("2 * x + 1")))
    def test_different_term_hash(self):
        self.assertNotEqual(semantic_hash(scalar()),semantic_hash(scalar("x*2+1")))
    def test_version(self):
        obj=encode(scalar());obj["schema"]=SCHEMA+1
        with self.assertRaises(ValueError):decode(obj)
    def test_primitive_version(self):
        obj=encode(scalar());obj["primitive_set"]="nonsense"
        with self.assertRaises(ValueError):decode(obj)
    def test_forged_term_type(self):
        obj=encode(scalar());obj["nodes"][0]["box"]["term"]["sort"]=ODD
        with self.assertRaises(ValueError):decode(obj)
    def test_unknown_primitive(self):
        obj=encode(scalar());obj["nodes"][0]["box"]["term"]["primitive"]="execute_arbitrary"
        with self.assertRaises(ValueError):decode(obj)
    def test_duplicate_key(self):
        with self.assertRaises(ValueError):loads('{"schema":1,"schema":1}')
    def test_partiality_retained(self):
        d=loads(dumps(scalar("x/x-x/x")))
        self.assertEqual(d.nodes[0].box.analyze().linear,"unknown")
        with self.assertRaises(ValueError):d.run(input=0)
    def test_invalid_wire(self):
        obj=encode(scalar());obj["nodes"][0]["wires"]["x"]="output"
        with self.assertRaises(ValueError):decode(obj)
    def test_collatz_roundtrip(self):
        replay=compile_box("replay",{"n":ODD,"a":CARRY,"k":NAT},"collatz_replay(n,a,k)")
        last=compile_box("last",{"t":TRACE},"collatz_result(t)")
        d=Diagram({"n":ODD,"a":CARRY,"k":NAT},
                  [Node("trace",replay,{"n":"n","a":"a","k":"k"}),Node("last",last,{"t":"trace"})],"last")
        self.assertEqual(loads(dumps(d)).run(n=7,a=(1,1,2,3,4),k=5),1)

if __name__=="__main__":unittest.main()
