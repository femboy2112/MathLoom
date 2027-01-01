import copy
from fractions import Fraction
from pathlib import Path
from random import Random
import unittest

from mathloom import document, weft
from mathloom.graph import PortRef, source_path
from mathloom.infer import compile_box


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def box(name, formula, inputs, wires):
    ports = {key: document.decode_sort(sort) for key, sort in inputs.items()}
    term = compile_box(name, ports, formula).term
    return {"id": name, "box": {"id": name, "inputs": inputs, "term": document.encode_term(term)},
            "wires": wires}


def definition(name, inputs, nodes, outputs, version=1):
    raw = {"id": name, "version": version, "inputs": inputs, "nodes": nodes,
           "outputs": {name: {"sort": sort, "source": source}
                       for name, (sort, source) in outputs.items()}}
    raw["sha256"] = document.definition_digest(raw)
    return raw


def instance(name, module, wires):
    return {"id": name, "module": {key: module[key] for key in ("id", "version", "sha256")},
            "wires": wires}


def port(name, output):
    return {"node": name, "port": output}


def root(inputs, nodes, output, definitions):
    return {"schema": 3, "primitive_set": "mathloom.core.v1", "inputs": inputs,
            "nodes": nodes, "output": output, "definitions": definitions}


class ModuleDocuments(unittest.TestCase):
    def scale(self, formula="m*x+b", version=1):
        inputs = {"x": "Q", "m": "Q", "b": "Q"}
        form = box("form", formula, inputs, {name: name for name in inputs})
        return definition("scale_and_shift", inputs, [form],
                          {"result": ("Q", "form"), "argument": ("Q", "x")}, version)

    def test_shared_definition_has_independent_bindings_and_explicit_ports(self):
        scale = self.scale()
        inputs = {"x": "Q", "m": "Q", "b": "Q", "y": "Q"}
        left = instance("left", scale, {"x": "x", "m": "m", "b": "b"})
        right = instance("right", scale, {"x": "y", "m": "m", "b": "b"})
        raw = root(inputs, [left, right], {"named": {
            "left": port("left", "result"), "right": port("right", "result"),
            "argument": port("right", "argument"),
        }}, [scale])
        diagram = document.decode(raw)
        self.assertIs(diagram.nodes[0].module, diagram.nodes[1].module)
        self.assertEqual(diagram.source_sorts[PortRef("right", "argument")], "Q")
        self.assertEqual(source_path(PortRef("right", "argument")), "right/@argument")
        self.assertEqual(diagram.run(x=2, y=4, m=Fraction(3, 2), b=1),
                         {"left": 4, "right": 7, "argument": 4})
        self.assertEqual(document.encode(diagram), raw)
        restored = document.loads(document.dumps(diagram))
        self.assertEqual(document.semantic_hash(restored), document.semantic_hash(diagram))
        self.assertEqual((restored.module_depth, restored.expanded_nodes), (1, 4))

    def test_versions_coexist_and_registry_order_is_canonical(self):
        first = self.scale("m*x+b")
        second = self.scale("m*x-b", version=2)
        inputs = first["inputs"]
        bindings = {name: name for name in inputs}
        a = instance("first", first, bindings)
        b = instance("second", second, bindings)
        outputs = {"named": {"node": port("first", "result"), "port": port("second", "result")}}
        forward = document.decode(root(inputs, [a, b], outputs, [first, second]))
        reversed_registry = document.decode(root(inputs, [a, b], outputs, [second, first]))
        self.assertEqual(document.dumps(forward), document.dumps(reversed_registry))
        self.assertEqual(forward.run(x=3, m=2, b=1), {"node": 7, "port": 5})

    def test_strict_identity_port_and_type_rejections(self):
        module = self.scale()
        inputs = {**module["inputs"], "n": "Nat"}
        call = instance("call", module, {"x": "x", "m": "m", "b": "b"})
        good = root(inputs, [call], {"single": port("call", "result")}, [module])
        mutations = (
            (lambda raw: raw["definitions"].append(module), "duplicate module"),
            (lambda raw: raw["nodes"][0]["module"].update({"sha256": "0"*64}), "stale module"),
            (lambda raw: raw["nodes"][0]["module"].update({"version": 99}), "unknown module"),
            (lambda raw: raw["definitions"][0]["inputs"].update({"x": "Int"}), "digest mismatch"),
            (lambda raw: raw["nodes"][0]["wires"].update({"x": "n"}), "incompatible wire"),
            (lambda raw: raw["nodes"][0]["wires"].update({"x": port("call", "result")}), "forward source"),
            (lambda raw: raw["output"].update({"single": "call"}), "unknown output"),
            (lambda raw: raw["output"].update({"single": port("call", "missing")}), "unknown output"),
            (lambda raw: raw["output"].update({"single": port("x", "result")}), "unknown output"),
        )
        for edit, error in mutations:
            with self.subTest(error=error):
                changed = copy.deepcopy(good)
                edit(changed)
                with self.assertRaisesRegex((TypeError, ValueError), error):
                    document.decode(changed)
        wrong_sort = definition("forged_output", {"x": "Q"}, [], {"value": ("Nat", "x")})
        with self.assertRaisesRegex(TypeError, "output sort"):
            document.decode_definitions([wrong_sort])

    def test_cycle_depth_and_compact_exponential_execution_are_rejected(self):
        fake = {"id": "recursive", "version": 1, "sha256": "0"*64}
        recursive = definition("recursive", {"x": "Q"}, [instance("child", fake, {"x": "x"})],
                               {"value": ("Q", port("child", "value"))})
        with self.assertRaisesRegex(ValueError, "cyclic module"):
            document.decode_definitions([recursive])
        for width, height in ((1, 12), (6, 5)):
            with self.subTest(width=width, height=height):
                chain = [definition("layer_0", {"x": "Q"}, [], {"value": ("Q", "x")})]
                for depth in range(1, height+1):
                    copies = [instance(f"child_{index}", chain[-1], {"x": "x"}) for index in range(width)]
                    chain.append(definition(f"layer_{depth}", {"x": "Q"}, copies,
                                           {"value": ("Q", port("child_0", "value"))}))
                top = root({"x": "Q"}, [instance("call", chain[-1], {"x": "x"})],
                           {"single": port("call", "value")}, chain)
                with self.assertRaisesRegex(ValueError, "expanded module"):
                    document.decode(top)

    def test_v1_and_v2_migrate_without_altering_result_shape(self):
        cases = (("collatz.json", {"n": 7, "a": (1, 1, 2, 3, 4), "k": 5}),
                 ("division.json", {"a": -13, "b": -5}))
        for example, inputs in cases:
            with self.subTest(example=example):
                original = document.loads((EXAMPLES / example).read_text())
                new = document.migrate(original, schema=3)
                self.assertEqual(document.encode(new)["definitions"], [])
                self.assertEqual(new.run(**inputs), original.run(**inputs))
                self.assertNotEqual(document.semantic_hash(new), document.semantic_hash(original))
                self.assertEqual(document.loads(document.dumps(new)).run(**inputs), original.run(**inputs))


class ModuleExecution(unittest.TestCase):
    def test_composed_analysis_keeps_unused_partial_nodes_and_paths(self):
        partial = box("unused", "x/(x-1)", {"x": "Q"}, {"x": "x"})
        inner = definition("partial", {"x": "Q"}, [partial], {"value": ("Q", "x")})
        outer = definition("wrap", {"x": "Q"}, [instance("inside", inner, {"x": "x"})],
                           {"value": ("Q", port("inside", "value"))})
        diagram = document.decode(root({"x": "Q"}, [instance("outside", outer, {"x": "x"})],
                                       {"single": "x"}, [outer, inner]))
        analysis = diagram.analyze()
        self.assertEqual((analysis.domain_status, analysis.linear), ("conditional", "unknown"))
        self.assertEqual(analysis.conditional_polynomial, {(1,): 1})
        self.assertIn("outside/inside/unused", analysis.obligations[0])
        sub, site = diagram.effect_sites()
        self.assertEqual((sub.source, sub.primitive), ("outside/inside/unused/1", "sub"))
        self.assertEqual((site.source, site.primitive, site.domain),
                         ("outside/inside/unused", "div", "denominator != 0"))
        self.assertIn("information-loss", site.effects)
        self.assertEqual(diagram.run(x=2), 2)
        completed = []
        with self.assertRaisesRegex(ValueError, "division by zero"):
            diagram.execute({"x": 1}, on_scope_closed=lambda *scope: completed.append(scope))
        self.assertFalse(any(kind == "module" for kind, _ in completed))

    def test_analysis_composes_exact_symbols_across_named_ports(self):
        square = box("square", "x*x", {"x": "Q"}, {"x": "x"})
        module = definition("square", {"x": "Q"}, [square], {"value": ("Q", "square")})
        use = box("cancel", "v-v+x", {"x": "Q", "v": "Q"}, {"x": "x", "v": port("s", "value")})
        diagram = document.decode(root({"x": "Q"}, [instance("s", module, {"x": "x"}), use],
                                       {"single": "cancel"}, [module]))
        report = diagram.analyze()
        self.assertEqual((report.linear, report.dependencies, report.obligations), ("proved", ("x",), ()))
        self.assertEqual(diagram.run(x=Fraction(-5, 3)), Fraction(-5, 3))

    def test_reusable_examples_compute_actual_named_outputs(self):
        line = document.loads((EXAMPLES / "weft_line.json").read_text())
        replay = document.loads((EXAMPLES / "weft_collatz.json").read_text())
        self.assertEqual(line.run(x=2, m=Fraction(3, 2), b=1), 4)
        self.assertEqual(replay.run(n=7, a=(1, 1, 2, 3, 4), k=5),
                         {"last_state": 1, "used_carries": (1, 1, 2, 3, 4)})
        with self.assertRaises(ValueError):
            replay.run(n=7, a=(1, 2), k=2)

    def test_grouping_holdout_preserves_prefix_on_generated_partial_graphs(self):
        random = Random(0x5EED)
        outcomes = set()

        def record(graph, inputs):
            values = []
            try:
                result = graph.execute(inputs, lambda *value: values.append(value))
            except ValueError as error:
                return ("undefined", str(error)), values
            return ("defined", result), values

        for _ in range(240):
            available, nodes = ["x", "y"], []
            for index in range(8):
                name = f"step_{index}"
                operation = random.choice(("+", "-", "*", "/"))
                nodes.append(box(name, f"a{operation}b", {"a": "Q", "b": "Q"},
                                 {"a": random.choice(available), "b": random.choice(available)}))
                available.append(name)
            old = document.decode({
                "schema": 2, "primitive_set": "mathloom.core.v1", "inputs": {"x": "Q", "y": "Q"},
                "nodes": nodes, "output": random.choice(available),
            })
            start = random.randrange(len(nodes))
            stop = random.randrange(start+1, len(nodes)+1)
            selected = [node["id"] for node in nodes[start:stop]]
            wrapped, info, mapping = weft.group(old, selected, "Holdout Box")
            restored, _, inverse = weft.ungroup(wrapped, info["instance"])
            inputs = {"x": random.randint(-3, 3), "y": random.randint(-3, 3)}
            result, values = record(old, inputs)
            wrapped_result, wrapped_values = record(wrapped, inputs)
            restored_result, restored_values = record(restored, inputs)
            self.assertEqual(wrapped_result, result)
            self.assertEqual(restored_result, result)
            comparable = [(mapping.apply(name), value) for name, value in values]
            comparable_paths = {name for name, _ in comparable}
            self.assertEqual([(name, value) for name, value in wrapped_values
                              if name in comparable_paths], comparable)
            self.assertEqual(restored_values, [(inverse.apply(name), value) for name, value in comparable])
            outcomes.add(result[0])
        self.assertEqual(outcomes, {"defined", "undefined"})
