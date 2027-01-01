from fractions import Fraction
from http.client import HTTPConnection
import json
from pathlib import Path
from threading import Event, Thread
import unittest
from unittest.mock import patch

from mathloom import document, weft
from mathloom.budget import ResourceLimit, RunCancelled
from mathloom.core import Q, TRACE
from mathloom.graph import Diagram, Node
from mathloom.infer import compile_box
from mathloom.live import RunFeed
from mathloom.observe import Event as Observation, execute_observed
from mathloom.watch import compile_watches
from mathloom.workbench import Workbench, WorkbenchServer


ROOT = Path(__file__).resolve().parents[1]


def flat_carry_graph():
    reference = document.loads((ROOT / "examples" / "collatz.json").read_text())
    carries = Node("carries", compile_box("carry_projection", {"t": TRACE}, "collatz_carries(t)"), {"t": "trace"})
    denominator = Node("domain_probe", compile_box("reciprocal", {"x": Q}, "1/x"), {"x": "x"})
    return Diagram({**reference.inputs, "x": Q}, [*reference.nodes, carries, denominator],
                   {"last": "output", "carries": "carries"})


def carry_specs():
    source_scope = {"kind": "source", "path": "trace"}
    data = (
        ("descent", "transition", "strict_descent", "native", "all", {"kind": "run"}),
        ("carry", "transition", "carry_identity", "native", "all", {"kind": "run"}),
        ("residue", "transition", "parity_residue", "parity_residue", "all", {"kind": "run"}),
        ("run_terminal", "state", "one", "native", "terminal", {"kind": "run"}),
        ("source_terminal", "state", "one", "native", "terminal", source_scope),
    )
    return [{"schema": 2, "id": id_, "source": f"trace.{selector}", "predicate": prop,
             "frame": frame, "quantifier": mode, "origin": "execution", "scope": scope}
            for id_, selector, prop, frame, mode, scope in data]


def event_view(event, source):
    return source, event.index, event.identity.kind, event.origin, event.value


def evidence_view(item):
    if item is None:
        return None
    return item.event.index, item.event.value, item.transported, item.result, item.note


class EncapsulationAcceptance(unittest.TestCase):
    def setUp(self):
        self.flat = flat_carry_graph()
        selected = [node.name for node in self.flat.nodes]
        self.nested, self.change, self.mapping = weft.group(self.flat, selected, "Replay and check")
        self.flat_specs = carry_specs()
        self.nested_specs = weft.transport_watches(self.flat, self.nested, self.flat_specs, self.mapping, limit=16)
        self.inputs = {"n": 7, "a": (1, 1, 2, 3, 4), "k": 5, "x": Fraction(2)}

    def execute_pair(self, inputs=None, *, event_limit=512, stop=None):
        def execute(graph, specs, run_id):
            interrupted = Event()

            def observe(item):
                if isinstance(item, Observation) and item.identity.kind == "transition" and item.index == 1:
                    interrupted.set()

            def checkpoint(value=None):
                if stop is not None and interrupted.is_set():
                    raise stop("Acceptance stop after the first comparable transition.")

            return execute_observed(graph, inputs or self.inputs, compile_watches(graph, specs),
                                    run_id=run_id, event_limit=event_limit, on_event=observe, checkpoint=checkpoint)

        flat = execute(self.flat, self.flat_specs, "flat")
        nested = execute(self.nested, self.nested_specs, "nested")
        self.assertEqual((nested.status, nested.result), (flat.status, flat.result))
        self.assertEqual(nested.dropped_events, flat.dropped_events)
        self.assertTrue(all(event.identity.run_id == "flat" for event in flat.events))
        self.assertTrue(all(event.identity.run_id == "nested" for event in nested.events))
        inverse = self.mapping.inverse()
        comparable = [event_view(event, path) for event in nested.events
                      if (path := inverse.apply(event.source)) is not None]
        self.assertEqual(comparable, [event_view(event, event.source) for event in flat.events])
        self.assertEqual(len({event.identity for event in nested.events}), len(nested.events))

        for old, moved in zip(flat.findings, nested.findings, strict=True):
            self.assertEqual(moved.source, self.mapping.apply(old.source))
            self.assertEqual((moved.verdict, moved.coverage, moved.frame_provenance),
                             (old.verdict, old.coverage, old.frame_provenance))
            self.assertEqual([evidence_view(item) for item in moved.evidence],
                             [evidence_view(item) for item in old.evidence])
            self.assertEqual(evidence_view(moved.first_counterexample), evidence_view(old.first_counterexample))
        for old, moved in zip(flat.dependencies, nested.dependencies, strict=True):
            self.assertEqual(moved.source, self.mapping.apply(old.source))
            self.assertEqual((moved.status, moved.assumptions, moved.proof_steps),
                             (old.status, old.assumptions, old.proof_steps))
            self.assertEqual([(item.derived, item.measured, item.agrees) for item in moved.checks],
                             [(item.derived, item.measured, item.agrees) for item in old.checks])
        return flat, nested

    def test_exact_result_obligations_carry_frames_and_first_counterexample(self):
        flat, nested = self.execute_pair()
        self.assertEqual(nested.result, {"last": 1, "carries": (1, 1, 2, 3, 4)})
        self.assertEqual(nested.findings[0].first_counterexample.event.value, (7, 11, 1))
        self.assertEqual(nested.findings[2].evidence[0].transported, (1, 2))
        self.assertEqual(nested.findings[2].frame_provenance.information_loss, "many-to-one")
        self.assertEqual(nested.dependencies[0].status, "checked_on_selected_events")
        self.assertTrue(any(closure.kind == "module" for closure in nested.closures))
        self.assertFalse(any(closure.kind == "module" for closure in flat.closures))
        mapped = []
        for item in self.flat.analyze()["last"].obligations:
            path, separator, predicate = item.partition(": ")
            mapped.append(self.mapping.apply(path) + separator + predicate)
        self.assertEqual(list(self.nested.analyze()["last"].obligations), mapped)

    def test_rejected_carry_and_unused_partial_node_preserve_prefix_and_scope(self):
        _, invalid = self.execute_pair({**self.inputs, "a": (1, 2), "k": 2})
        self.assertEqual(invalid.status, "undefined")
        self.assertEqual([event.value for event in invalid.events if event.identity.kind == "transition"], [(7, 11, 1)])
        self.assertEqual(invalid.findings[0].verdict, "did_not_hold")
        self.assertEqual(invalid.findings[-1].verdict, "indeterminate")
        self.assertFalse(any(item.kind == "module" for item in invalid.closures))

        _, dead_partial = self.execute_pair({**self.inputs, "x": Fraction(0)})
        self.assertEqual(dead_partial.status, "undefined")
        self.assertEqual(dead_partial.findings[-2].verdict, "indeterminate")
        self.assertEqual(dead_partial.findings[-1].verdict, "verified")
        self.assertIn("division by zero", dead_partial.error)

    def test_event_aligned_stops_and_retention_preserve_comparable_prefix(self):
        for stop, status in ((RunCancelled, "cancelled"), (ResourceLimit, "budget_exceeded")):
            with self.subTest(status=status):
                _, nested = self.execute_pair(stop=stop)
                self.assertEqual(nested.status, status)
                self.assertEqual(nested.findings[0].verdict, "did_not_hold")
                self.assertEqual(nested.findings[-1].verdict, "indeterminate")
        _, retained = self.execute_pair(event_limit=8)
        self.assertGreater(retained.dropped_events, 0)
        self.assertEqual(retained.findings[0].verdict, "did_not_hold")
        self.assertEqual(retained.findings[-1].verdict, "indeterminate")

    def test_unwrap_rebases_internal_watches_and_refuses_removed_scope(self):
        flat, _, mapping = weft.ungroup(self.nested, self.change["instance"])
        rebased = weft.transport_watches(self.nested, flat, self.nested_specs, mapping, limit=16)
        self.assertEqual(rebased, self.flat_specs)
        boundary = {**self.nested_specs[-1], "scope": {"kind": "module", "path": self.change["instance"]}}
        with self.assertRaisesRegex(ValueError, "removed scope"):
            weft.transport_watches(self.nested, flat, [boundary], mapping, limit=16)


class PortableOperations(unittest.TestCase):
    def setUp(self):
        self.api = Workbench()
        self.examples = {item["id"]: item for item in self.api.bootstrap()["examples"]}

    def call(self, route, **payload):
        return self.api.dispatch(route, {"version": 1, **payload})

    def test_line_group_export_import_and_explicit_single_instance_revision(self):
        line = self.examples["line"]
        group = self.call("group", document=line["document"], nodes=["multiply", "line"], name="Scale and shift")
        portable = self.call("box-export", document=group["document"], definition=group["definition"])["bundle"]
        imported = self.call("box-import", document=self.examples["blank"]["document"], text=json.dumps(portable))
        self.assertEqual(imported["definition"], group["definition"])
        self.assertEqual(imported["document"]["definitions"], portable["definitions"])
        raw = group["document"]
        first = raw["nodes"][0]
        raw["nodes"].append({**first, "id": "second"})
        output = raw["output"]["single"]
        raw["output"] = {"named": {"first": output, "second": {**output, "node": "second"}}}
        old = raw["definitions"][0]
        body = {key: old[key] for key in ("inputs", "nodes", "outputs")}
        body = json.loads(json.dumps(body))
        add = body["nodes"][-1]["box"]
        add["term"] = self.call("formula", formula="left + right + 1", inputs=add["inputs"])["term"]
        revision = self.call("box-revise", document=raw, instance="second", body=body)
        self.assertEqual(revision["definition"]["version"], 2)
        self.assertEqual(revision["document"]["nodes"][0]["module"], group["definition"])
        run = self.call("run", document=revision["document"], inputs=line["inputs"])
        self.assertEqual(run["output"], {"first": "4", "second": "5"})

    def test_exact_matrix_reuses_dot_product_and_observes_length_at_the_selected_point(self):
        example = self.examples["plane"]
        for entries in (((0, -1), (1, 0)), ((2, 1), (0, 3)), ((0, 0), (0, 0))):
            with self.subTest(entries=entries):
                x, y = Fraction(3, 2), Fraction(2)
                u = entries[0][0] * x + entries[0][1] * y
                v = entries[1][0] * x + entries[1][1] * y
                expected_delta = u*u + v*v - x*x - y*y
                run = self.call("run", document=example["document"],
                                inputs={**example["inputs"], "matrix": [list(row) for row in entries]},
                                watches=example["watches"])
                self.assertEqual(run["output"], {"x": str(u), "y": str(v)})
                self.assertEqual(run["values"]["length_change"], str(expected_delta))
                finding = run["report"]["findings"][0]
                self.assertEqual(finding["verdict"], "verified" if expected_delta == 0 else "did_not_hold")
                self.assertEqual(finding["evidence_kind"], "finite_observation")
                self.assertIn("apply_matrix/project_x/@value", run["values"])
                self.assertIn("apply_matrix/project_y/@value", run["values"])

    def test_discontinuous_selection_refused_and_portable_duplicate_key_rejected(self):
        parabola = self.examples["parabola"]["document"]
        with self.assertRaisesRegex(ValueError, "consecutive blocks"):
            self.call("group", document=parabola, nodes=["shift", "scale"], name="Jump")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.call("box-import", document=parabola, text='{"schema":1,"schema":1}')


class LiveTransport(unittest.TestCase):
    def setUp(self):
        self.server = WorkbenchServer(("127.0.0.1", 0))
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def connection(self):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        return connection

    def post(self, route, payload):
        connection = self.connection()
        connection.request("POST", f"/api/v1/{route}", json.dumps({"version": 1, **payload}),
                           {"Content-Type": "application/json"})
        return connection.getresponse()

    def test_stream_delivers_nested_progress_before_cancel_and_authoritative_result(self):
        raw = document.encode(flat_carry_graph())
        grouped = self.server.workbench.dispatch("group", {"version": 1, "document": raw,
            "nodes": ["trace", "output", "carries", "domain_probe"], "name": "Replay and check"})
        paused, resume = Event(), Event()

        def observe_then_wait(*args, on_event, **kwargs):
            def sink(item):
                on_event(item)
                if isinstance(item, Observation) and item.identity.kind == "transition" and not paused.is_set():
                    paused.set()
                    resume.wait(5)
            return execute_observed(*args, on_event=sink, **kwargs)

        with patch("mathloom.workbench.execute_observed", side_effect=observe_then_wait):
            stream = self.post("run-stream", {"run_id": "weft-live-test", "document": grouped["document"],
                                             "inputs": {"x": "2", "n": "7", "k": "5", "a": [1, 1, 2, 3, 4]}})
            try:
                self.assertEqual(stream.getheader("Content-Type"), "application/x-ndjson; charset=utf-8")
                self.assertEqual(json.loads(stream.readline())["kind"], "start")
                seen = []
                while not any(item["identity"]["kind"] == "transition" for item in seen):
                    batch = json.loads(stream.readline())
                    self.assertEqual((batch["kind"], batch["run_id"]), ("events", "weft-live-test"))
                    seen.extend(batch["events"])
                self.assertTrue(paused.wait(2))
                event = next(item for item in seen if item["identity"]["kind"] == "transition")
                self.assertEqual(event["identity"]["module_path"], ["replay_and_check"])
                self.assertEqual(event["value"], ["7", "11", "1"])
                self.assertTrue(json.loads(self.post("cancel", {"run_id": "weft-live-test"}).read())["cancelled"])
            finally:
                resume.set()
            final = [json.loads(line) for line in stream.readlines()][-1]
        self.assertEqual((final["kind"], final["run_id"]), ("result", "weft-live-test"))
        report = final["result"]["report"]
        self.assertEqual(report["status"], "cancelled")
        self.assertFalse(any(closure["kind"] in ("module", "run") for closure in report["closures"]))
        self.assertIn(event, report["events"])
        self.assertTrue(any(finding["first_counterexample"] for finding in report["findings"]))

    def test_slow_delivery_buffer_drops_live_items_but_keeps_final_complete(self):
        feed = RunFeed("slow", max_pending=1)
        feed.record("first")
        feed.record("extra")
        feed.finish("result", {"all_retained": ["first", "extra"]})
        start, batch, final = feed.frames()
        self.assertEqual(start["kind"], "start")
        self.assertEqual(batch["events"], ["first"])
        self.assertEqual(final["dropped_live"], 1)
        self.assertEqual(final["result"]["all_retained"], ["first", "extra"])
