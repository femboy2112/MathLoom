import copy
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import unittest

from mathloom import document
from mathloom.budget import ResourceLimit, request_budget
from mathloom.core import PRIMITIVES, Trace, valid
from mathloom.graph import Diagram, Node
from mathloom.infer import compile_box
from mathloom.primitives import GENERIC_IDS, resolve_primitive
from mathloom.sorts import BOOL, CARRY, INT, NAT, ODD, POS, Q, TRACE, Product, Sequence


ROOT = Path(__file__).resolve().parents[1]


class PrimitiveContracts(unittest.TestCase):
    def test_exact_arithmetic_and_explicit_inclusions(self):
        cases = {
            "nat_succ": ((0,), 1), "nat_pred": ((4,), 3),
            "nat_add": ((2, 4), 6), "nat_mul": ((2, 4), 8),
            "int_add": ((-4, 2), -2), "int_sub": ((-4, 2), -6),
            "int_mul": ((-4, 2), -8), "int_neg": ((-4,), 4),
            "int_divmod": ((-13, -5), (3, 2)), "nat_to_int": ((0,), 0),
            "int_to_q": ((-4,), Fraction(-4)),
            "rat_make": ((-5, 10), Fraction(-1, 2)),
            "rat_recip": ((Fraction(-2, 3),), Fraction(-3, 2)),
            "rat_parts": ((Fraction(-15, 35),), (-3, 7)),
        }
        for name, (args, expected) in cases.items():
            with self.subTest(name=name):
                operation = PRIMITIVES[name]
                self.assertEqual(operation.run(*args), expected)
                with self.assertRaises(TypeError):
                    operation.run(True, *args[1:])
        for name, args in (("nat_pred", (0,)), ("int_divmod", (2, 0)), ("rat_recip", (0,))):
            with self.subTest(name=name), self.assertRaises(ValueError):
                PRIMITIVES[name].run(*args)

    def test_quotient_and_remainder_with_signed_divisors(self):
        for n in range(-17, 18):
            for d in (-7, -3, -2, 1, 3, 4):
                with self.subTest(n=n, d=d):
                    q, r = PRIMITIVES["int_divmod"].run(n, d)
                    self.assertEqual(n, d*q+r)
                    self.assertTrue(0 <= r < abs(d))

    def test_sequence_slice_concat_and_exact_additive_fold(self):
        seq = Sequence(Q)
        values = (Fraction(1, 2), Fraction(1, 3), Fraction(-5, 6))
        sl = resolve_primitive("seq_slice", (seq, NAT, NAT))
        self.assertEqual(sl.run(values, 1, 3), values[1:])
        self.assertEqual(sl.run(values, 0, 0), ())
        self.assertEqual(resolve_primitive("seq_length", (seq,)).run(values), 3)
        self.assertEqual(resolve_primitive("seq_concat", (seq, seq)).run((), values), values)
        for lo, hi in ((2, 1), (0, 4)):
            with self.assertRaises(ValueError):
                sl.run(values, lo, hi)
        with self.assertRaises(TypeError):
            resolve_primitive("seq_concat", (seq, Sequence(NAT)))
        for suffix, data, expected in (("q", values, 0), ("nat", (8, 1, 2), 11), ("int", (-5, 9), 4)):
            with self.subTest(suffix=suffix):
                fold = PRIMITIVES[f"seq_sum_{suffix}"]
                self.assertEqual(fold.run(data), expected)
                self.assertEqual(fold.run(()), 0)
                with self.assertRaises(TypeError):
                    fold.run((True,))

    def test_carry_keeps_role_and_checked_replay(self):
        exponents = (1, 1, 2, 3, 4)
        replay = PRIMITIVES["collatz_replay"].run(7, exponents, 5)
        self.assertEqual(PRIMITIVES["collatz_step"].run(7), (11, 1))
        self.assertEqual(PRIMITIVES["collatz_states"].run(replay), (7, 11, 17, 13, 5, 1))
        self.assertEqual(PRIMITIVES["carry_exponents"].run(replay.carries), exponents)
        self.assertEqual(PRIMITIVES["carry_from_exponents"].run(exponents), exponents)
        self.assertEqual(PRIMITIVES["carry_slice"].run(exponents, 3, 5), (3, 4))
        self.assertEqual(PRIMITIVES["carry_concat"].run((1,), exponents[1:]), exponents)
        with self.assertRaises(ValueError):
            PRIMITIVES["carry_slice"].run(exponents, 1, 6)
        with self.assertRaises(TypeError):
            PRIMITIVES["carry_from_exponents"].run((0,))
        self.assertFalse(valid(TRACE, Trace((7, 11), (1 << 50,))))
        self.assertFalse(valid(TRACE, Trace((7,), None)))

    def test_catalog_signatures_have_registered_runtime_contracts(self):
        catalog = document.catalog()
        self.assertEqual({entry["id"] for entry in catalog}, set(PRIMITIVES) | GENERIC_IDS)
        self.assertEqual(len({entry["key"] for entry in catalog}), len(catalog))
        for entry in catalog:
            with self.subTest(key=entry["key"]):
                inputs = tuple(document.decode_sort(port["sort"]) for port in entry["inputs"])
                contract = resolve_primitive(entry["id"], inputs)
                self.assertEqual(entry["output"], document.encode_sort(contract.output))
                self.assertTrue(entry["description"])
                self.assertTrue(entry["domain"])
        projections = [row for row in catalog if row["id"] in ("first", "second")]
        self.assertTrue(all("information-loss" in row["effects"] for row in projections))

    def test_structural_contract_preserves_both_values_until_projection(self):
        pair = compile_box("pair", {"x": NAT, "y": Sequence(BOOL)}, "pair(identity(x),y)")
        self.assertEqual(pair.output, Product(NAT, Sequence(BOOL)))
        self.assertEqual(pair.run(x=11, y=(True, False)), (11, (True, False)))
        first = compile_box("first", {"p": pair.output}, "first(p)")
        self.assertEqual(first.run(p=(11, (True, False))), 11)
        with self.assertRaises(TypeError):
            compile_box("bad", {"x": NAT}, "second(x)")


class ComposedInference(unittest.TestCase):
    def test_nonlinear_intermediate_cancels_globally(self):
        square = compile_box("square", {"x": Q}, "x*x")
        combine = compile_box("combine", {"z": Q, "t": Q}, "z-z+t")
        diagram = Diagram({"x": Q}, [Node("square", square, {"x": "x"}),
                                    Node("out", combine, {"z": "square", "t": "x"})], "out")
        report = diagram.analyze()
        self.assertEqual((report.linear, report.dependencies, report.domain_status),
                         ("proved", ("x",), "total"))
        self.assertEqual(diagram.run(x=Fraction(-7, 3)), Fraction(-7, 3))

    def test_rational_polynomial_quotient_remains_conditional(self):
        box = compile_box("holdout", {"x": Q, "y": Q}, "((x-y)*(x+y))/(x-y)")
        report = box.analyze()
        self.assertEqual(report.linear, "unknown")
        self.assertEqual(report.domain_status, "conditional")
        self.assertEqual(report.conditional_polynomial, {(1, 0): 1, (0, 1): 1})
        self.assertTrue(report.obligations)
        self.assertEqual(box.run(x=3, y=2), 5)
        with self.assertRaises(ValueError):
            box.run(x=2, y=2)

    def test_drop_projection_and_disconnected_node_preserve_domain(self):
        partial = compile_box("partial", {"x": Q}, "first(pair(x,1/(x-1)))")
        graph = Diagram({"x": Q}, [Node("unused", partial, {"x": "x"})], "x")
        report = graph.analyze()
        self.assertEqual(report.conditional_polynomial, {(1,): 1})
        self.assertIn("unused", report.obligations[0])
        self.assertEqual(report.linear, "unknown")
        self.assertEqual(graph.run(x=3), 3)
        with self.assertRaises(ValueError):
            graph.run(x=1)

    def test_exact_fixed_parameter_slice_distinct_from_joint_claim(self):
        box = compile_box("line", {"x": Q, "m": Q, "b": Q}, "m*x+b")
        chart = Diagram({"x": Q, "m": Q, "b": Q, "unused": NAT},
                        [Node("out", box, {"x": "x", "m": "m", "b": "b"})], "out")
        self.assertEqual(chart.analyze().affine, "unknown")
        self.assertEqual(chart.analyze(fixed_inputs={"unused": 1}).affine, "refuted")
        report = chart.analyze(fixed_inputs={"m": Fraction(3, 2), "b": 0, "unused": 1})
        self.assertEqual((report.affine, report.linear, report.variables), ("proved", "proved", ("x",)))
        self.assertEqual(report.fixed_inputs, {"m": Fraction(3, 2), "b": 0, "unused": 1})
        self.assertEqual(report.polynomial, {(1,): Fraction(3, 2)})
        with self.assertRaises(TypeError):
            chart.analyze(fixed_inputs={"unused": -1})

    def test_empty_domain_and_opaque_divisor_have_distinct_outcomes(self):
        impossible = compile_box("impossible", {"x": Q}, "1/((x*x-x*x)/(x+1))").analyze()
        opaque = compile_box("opaque", {"x": Q}, "1/(abs(x)+1)").analyze()
        self.assertEqual(impossible.domain_status, "empty-domain")
        self.assertIsNone(impossible.conditional_polynomial)
        self.assertEqual(opaque.domain_status, "conditional")
        self.assertIsNone(opaque.conditional_polynomial)

    def test_analysis_and_runtime_budgets_keep_claims_scoped(self):
        box = compile_box("square", {"x": Q}, "x*x")
        nodes, wire = [], "x"
        for index in range(10):
            name = f"square{index}"
            nodes.append(Node(name, box, {"x": wire}))
            wire = name
        diagram = Diagram({"x": Q}, nodes, wire)
        analysis = diagram.analyze()
        self.assertEqual((analysis.linear, analysis.domain_status), ("unknown", "total"))
        self.assertEqual(diagram.run(x=2), 2**1024)
        with request_budget(work=9), self.assertRaises(ResourceLimit):
            diagram.run(x=2)


class DocumentV2(unittest.TestCase):
    def test_v1_hash_and_migration_stay_explicit(self):
        d1 = document.loads((ROOT / "examples/collatz.json").read_text())
        self.assertEqual(document.semantic_hash(d1),
                         "d025971b8d45ca982b36e30f9c5feca560f141f3f53980e7f0ac8d95e3ada95f")
        d2 = document.migrate(d1)
        self.assertEqual(d1.schema, 1)
        self.assertEqual(d2.schema, 2)
        self.assertEqual(document.loads(document.dumps(d2)).schema, 2)
        self.assertNotEqual(document.semantic_hash(d1), document.semantic_hash(d2))
        inputs = {"n": 7, "a": (1, 1, 2, 3, 4), "k": 5}
        self.assertEqual(d1.run(**inputs), d2.run(**inputs))

    def test_typed_constants_named_outputs_and_strict_v2_rejections(self):
        graph = Diagram({"x": Sequence(NAT)}, [
            Node("slice", compile_box("slice", {"x": Sequence(NAT)}, "seq_slice(x,nat(0),nat(2))"),
                 {"x": "x"}),
            Node("flag", compile_box("flag", {}, "True"), {}),
        ], {"sliced": "slice", "flag": "flag"})
        raw = document.encode(graph)
        self.assertEqual(raw["schema"], 2)
        self.assertEqual(raw["inputs"], {"x": {"sequence": NAT}})
        self.assertEqual(document.loads(document.dumps(graph)).run(x=(1, 2, 3)),
                         {"sliced": (1, 2), "flag": True})
        self.assertEqual(document.encode(document.decode(raw)), raw)
        for change in (
            lambda d: d["inputs"].update({"x": {"sequence": INT}}),
            lambda d: d["nodes"][0]["box"]["term"]["args"][1].update({"value": "-0"}),
            lambda d: d["nodes"][0]["box"]["term"]["args"][1].update({"value": "-1"}),
            lambda d: d["nodes"][1]["box"].update({"id": "\ud800"}),
            lambda d: d["output"].update({"bad": "missing"}),
        ):
            changed = copy.deepcopy(raw)
            change(changed)
            with self.assertRaises((TypeError, ValueError)):
                document.decode(changed)
        with self.assertRaises(ValueError):
            compile_box("constant", {}, "integer(" + "9"*1001 + ")")

    def test_v2_cli_named_outputs(self):
        example = ROOT / "examples/division.json"
        check = subprocess.check_output([sys.executable, "-m", "mathloom", "check", str(example)], cwd=ROOT)
        run = subprocess.check_output([sys.executable, "-m", "mathloom", "run", str(example),
                                       "--inputs", '{"a":"-13","b":"-5"}'], cwd=ROOT)
        self.assertEqual(json.loads(check)["output"], {"quotient": INT, "remainder": NAT})
        self.assertEqual(json.loads(run), {"result": {"quotient": 3, "remainder": 2}})
