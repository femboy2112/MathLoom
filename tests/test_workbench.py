import json
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from threading import Event, Thread
import unittest
from unittest.mock import patch

from mathloom import document
from mathloom.core import Q
from mathloom.graph import Diagram, Node
from mathloom.infer import compile_box
from mathloom.workbench import Workbench, WorkbenchServer, execute_observed


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.workbench = Workbench()
        self.examples = {item["id"]: item for item in self.workbench.bootstrap()["examples"]}

    def dispatch(self, route, **data):
        return self.workbench.dispatch(route, {"version": 1, **data})

    def run_example(self, name, **overrides):
        example = self.examples[name]
        return self.dispatch("run", **({"document": example["document"], "inputs": example["inputs"]} | overrides))

    def test_line_exact_value_analysis_and_samples(self):
        line = self.examples["line"]
        checked = self.dispatch("check", document=line["document"])
        self.assertEqual(checked["sha256"], document.semantic_hash(document.decode(line["document"])))
        self.assertEqual(checked["analysis"]["degree"], 2)
        self.assertEqual(checked["analysis"]["affine"], "refuted")
        self.assertEqual(checked["analysis"]["linear"], "refuted")
        run = self.run_example("line", plot={"input": "x", "min": "-1/3", "max": "1/3", "samples": 3})
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["output"], "4")
        self.assertEqual(run["values"]["multiply"], "3")
        self.assertEqual(run["plot"]["points"], [
            {"x": "-1/3", "y": "1/2"}, {"x": "0", "y": "1"}, {"x": "1/3", "y": "3/2"},
        ])
        self.assertEqual(run["plot"]["connection"], "continuous-polynomial")
        sliced = run["plot"]["analysis"]
        self.assertEqual((sliced["affine"], sliced["linear"], sliced["variables"]), ("proved", "refuted", ["x"]))
        self.assertEqual(sliced["fixed_inputs"], {"b": "1", "m": "3/2"})

    def test_plot_passes_around_an_undefined_exact_input(self):
        box = compile_box("reciprocal", {"x": Q}, "1/x")
        graph = Diagram({"x": Q}, [Node("reciprocal", box, {"x": "x"})], "reciprocal")
        run = self.dispatch("run", document=document.encode(graph), inputs={"x": "0"},
                            plot={"input": "x", "min": "-1", "max": "1", "samples": 3})
        self.assertEqual(run["status"], "undefined")
        self.assertIsNone(run["output"])
        self.assertEqual([point["y"] for point in run["plot"]["points"]], ["-1", None, "1"])
        self.assertEqual(run["plot"]["connection"], "samples-only")

    def test_unsampled_pole_does_not_license_connecting_points(self):
        box = compile_box("pole", {"x": Q}, "1/(x-1/3)")
        graph = Diagram({"x": Q}, [Node("pole", box, {"x": "x"})], "pole")
        run = self.dispatch("run", document=document.encode(graph), inputs={"x": "0"},
                            plot={"input": "x", "min": "0", "max": "1", "samples": 9})
        # All nine samples exist, but x=1/3 is an undefined point between samples.
        self.assertTrue(all(point["y"] is not None for point in run["plot"]["points"]))
        self.assertEqual(run["plot"]["analysis"]["domain_status"], "conditional")
        self.assertEqual(run["plot"]["connection"], "samples-only")
        singular = self.dispatch("run", document=document.encode(graph), inputs={"x": "1/3"})
        self.assertEqual(singular["status"], "undefined")

    def test_formula_is_restricted_and_preserves_partiality(self):
        formula = self.dispatch("formula", formula="x/x - x/x", inputs={"x": Q})
        self.assertEqual(formula["term"]["primitive"], "sub")
        self.assertEqual(formula["analysis"]["linear"], "unknown")
        self.assertTrue(formula["analysis"]["obligations"])
        with self.assertRaises(ValueError):
            self.dispatch("formula", formula="(lambda y: y)(x)", inputs={"x": Q})

    def test_collatz_frame_and_terminal_witness_are_scoped(self):
        run = self.run_example("collatz", inputs={"n": "7", "a": ["1", "1", "2", "3", "4"], "k": "4"})
        self.assertEqual(run["output"], "5")
        self.assertEqual(run["values"]["trace"], {"states": ["7", "11", "17", "13", "5"],
                                                   "carries": ["1", "1", "2", "3"]})
        findings = {item["property_id"]: item for item in run["report"]["findings"]}
        self.assertEqual(findings["one"]["verdict"], "did_not_hold")
        self.assertEqual(findings["one"]["first_counterexample"]["event"]["index"], 4)
        residue = findings["parity_residue"]
        self.assertEqual(residue["frame_provenance"]["information_loss"], "many-to-one")
        self.assertEqual(residue["evidence"][0]["event"]["value"], ["7", "11", "1"])
        self.assertEqual(residue["evidence"][0]["transported"], ["1", "2"])
        self.assertEqual(residue["scope"], "observed finite run only")

    def test_structured_values_and_named_outputs(self):
        sort = {"product": ["Int", {"sequence": "Nat"}]}
        raw = {"schema": 2, "primitive_set": "mathloom.core.v1", "inputs": {"p": sort},
               "nodes": [], "output": {"pair": "p"}}
        value = ["9007199254740993", ["0", "42"]]
        run = self.dispatch("run", document=raw, inputs={"p": value})
        self.assertEqual(run["output"], {"pair": value})
        self.assertEqual(self.dispatch("check", document=raw)["output_type"], {"pair": sort})
        with self.assertRaises(ValueError):
            self.dispatch("run", document=raw, inputs={"p": [9007199254740993, []]})

    def test_file_open_validates_raw_keys_and_preserves_exact_text(self):
        line = self.examples["line"]["document"]
        artifact = {"kind": "mathloom-workbench", "version": 1, "document": line,
                    "inputs": {"x": "9007199254740993", "m": "3/2", "b": "1"},
                    "formulas": {"line": "m*x+b"}}
        loaded = self.dispatch("open", text=json.dumps(artifact))
        self.assertEqual(loaded["document"], line)
        self.assertEqual(loaded["workspace"]["inputs"], artifact["inputs"])
        self.assertEqual(loaded["workspace"]["formulas"], artifact["formulas"])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.dispatch("open", text=json.dumps(artifact).replace('"version": 1', '"version": 1,"version": 1'))
        with self.assertRaisesRegex(ValueError, "exact decimal or fraction"):
            self.dispatch("open", text=json.dumps(artifact).replace('"9007199254740993"', '1e-324'))

    def test_cancel_reaches_execution_and_returns_partial_report(self):
        registered, resume = Event(), Event()

        def synchronize(*args, **kwargs):
            registered.set()
            if not resume.wait(5):
                raise RuntimeError("The test failed to release the run.")
            return execute_observed(*args, **kwargs)

        with patch("mathloom.workbench.execute_observed", side_effect=synchronize), ThreadPoolExecutor() as pool:
            future = pool.submit(self.run_example, "collatz", run_id="cancellation-test")
            try:
                self.assertTrue(registered.wait(5))
                self.assertEqual(self.dispatch("cancel", run_id="cancellation-test"), {"cancelled": True})
            finally:
                resume.set()
            run = future.result(timeout=5)
        self.assertEqual(run["status"], "cancelled")
        self.assertFalse(run["report"]["halted_normally"])
        self.assertTrue(all(item["verdict"] == "indeterminate" for item in run["report"]["findings"]))
        self.assertEqual(self.dispatch("cancel", run_id="cancellation-test"), {"cancelled": False})


class WorkbenchHTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = WorkbenchServer(("127.0.0.1", 0))
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body, headers or {})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_bootstrap_and_error_envelopes(self):
        status, reply = self.request("GET", "/api/v1/bootstrap")
        self.assertEqual((status, reply["version"], reply["ok"]), (200, 1, True))
        self.assertIn("catalog", reply)
        status, reply = self.request("POST", "/api/v1/run", '{"version":1,"version":2}',
                                     {"Content-Type": "application/json"})
        self.assertEqual((status, reply["version"], reply["ok"]), (400, 1, False))
        self.assertEqual(reply["error"]["code"], "invalid_request")

    def test_cross_origin_and_non_workbench_paths_are_refused(self):
        status, reply = self.request("GET", "/api/v1/bootstrap", headers={"Origin": "https://example.com"})
        self.assertEqual((status, reply["error"]["code"]), (403, "origin"))
        status, reply = self.request("GET", "/.git/config")
        self.assertEqual((status, reply["error"]["code"]), (404, "not_found"))
