"""Nested event identity, explicit closure, and passive live delivery."""

from dataclasses import replace
from fractions import Fraction
import unittest

from mathloom import document
from mathloom.budget import RunCancelled
from mathloom.core import CARRY, NAT, ODD, Q, TRACE
from mathloom.graph import Diagram, ModuleNode, Node, PortRef
from mathloom.infer import compile_box
from mathloom.observe import Event, ScopeClosure, Verdict, compile_watches, execute_observed, watch_catalog


REPLAY_INPUTS = {"n": ODD, "a": CARRY, "k": NAT}
GOOD = {"n": 7, "a": (1, 1, 2, 3, 4), "k": 5}


def formula_diagram(formula, inputs=None):
    inputs = REPLAY_INPUTS if inputs is None else inputs
    box = compile_box("calculation", inputs, formula)
    return Diagram(inputs, [Node("calculation", box, dict(zip(inputs, inputs)))], "calculation")


def watch(id_, source, predicate="one", *, frame="native", quantifier="terminal", origin="any", scope=None):
    spec = {"schema": 2, "id": id_, "source": source, "predicate": predicate,
            "frame": frame, "quantifier": quantifier, "origin": origin}
    if scope is not None:
        spec["scope"] = scope
    return spec


def replay_module():
    flat = formula_diagram("identity(collatz_replay(n, a, k))")
    slot = {"id": "Replay", "version": 1, "inputs": dict(REPLAY_INPUTS),
            "nodes": document.encode(flat)["nodes"],
            "outputs": {"out": {"sort": TRACE, "source": "calculation"}}}
    slot["sha256"] = document.definition_digest(slot)
    return document.decode_definitions([slot])["Replay", 1]


class HierarchicalObservations(unittest.TestCase):
    def test_nested_replay_is_live_even_when_formula_returns_only_last_state(self):
        diagram = formula_diagram("collatz_result(collatz_replay(n, a, k))")
        watches = compile_watches(diagram, [watch("terminal", "calculation/0.state", origin="execution")])
        delivered = []
        run = execute_observed(diagram, GOOD, watches, run_id="scope-test", on_event=delivered.append)
        self.assertEqual((run.result, run.run_id), (1, "scope-test"))
        self.assertEqual(run.findings[0].verdict, Verdict.VERIFIED)
        transition = next(event for event in run.events if event.key == "calculation/0.transition@1")
        self.assertEqual(transition.value, (7, 11, 1))
        identity = transition.identity
        self.assertEqual((identity.schema, identity.run_id, identity.module_path, identity.node,
                          identity.term_path, identity.index, identity.kind, identity.origin),
                         (2, "scope-test", (), "calculation", (0,), 1, "transition", "execution"))
        nested_close = next(item for item in run.closures if item.path == "calculation/0")
        result_event = next(event for event in run.events if event.key == "calculation")
        self.assertLess(transition.sequence, nested_close.sequence)
        self.assertLess(nested_close.sequence, result_event.sequence)
        self.assertEqual([item.sequence for item in delivered], list(range(len(delivered))))
        self.assertEqual(delivered[-1], run.closures[-1])
        self.assertEqual(delivered[-1].kind, "run")

    def test_nested_identity_keeps_live_and_projected_events_distinct(self):
        diagram = formula_diagram("identity(collatz_replay(n, a, k))")
        run = execute_observed(diagram, GOOD, compile_watches(diagram))
        found = {event.key: event for event in run.events}
        nested, wrapper = found["calculation/0.transition@1"], found["calculation.transition@1"]
        self.assertEqual(nested.value, wrapper.value)
        self.assertEqual((nested.origin, wrapper.origin), ("execution", "trace_projection"))
        self.assertNotEqual(nested.identity, wrapper.identity)
        self.assertLess(nested.sequence, wrapper.sequence)
        invalid = execute_observed(diagram, {**GOOD, "a": (1, 2), "k": 2}, compile_watches(diagram))
        self.assertEqual(invalid.status, "undefined")
        self.assertIn("calculation/0.transition@1", {event.key for event in invalid.events})
        self.assertNotIn("trace_projection", {event.origin for event in invalid.events})
        self.assertFalse(any(closure.path in ("calculation/0", "calculation") for closure in invalid.closures))

    def test_closed_nested_source_retains_terminal_verdict_after_sibling_failure(self):
        inputs = {**REPLAY_INPUTS, "b": CARRY}
        diagram = formula_diagram("pair(collatz_replay(n, a, k), collatz_replay(n, b, k))", inputs)
        first_scope = {"kind": "source", "path": "calculation/0"}
        second_scope = {"kind": "source", "path": "calculation/1"}
        specs = [watch("local", "calculation/0.state", scope=first_scope),
                 watch("whole", "calculation/0.state"),
                 watch("unfinished", "calculation/1.state", scope=second_scope)]
        run = execute_observed(diagram, {**GOOD, "b": (1, 2, 2, 3, 4)}, compile_watches(diagram, specs))
        self.assertEqual(run.status, "undefined")
        self.assertEqual([finding.verdict for finding in run.findings],
                         [Verdict.VERIFIED, Verdict.INDETERMINATE, Verdict.INDETERMINATE])
        self.assertEqual(run.findings[0].scope_selector.path, "calculation/0")
        self.assertEqual(run.findings[2].coverage.matched, 2)
        self.assertNotIn("calculation/1", {item.path for item in run.closures})
        self.assertFalse(any(item.kind == "run" for item in run.closures))

    def test_duplicate_module_instances_have_distinct_live_identities_and_named_ports(self):
        module = replay_module()
        diagram = Diagram(REPLAY_INPUTS, [ModuleNode(name, module, dict(zip(REPLAY_INPUTS, REPLAY_INPUTS)))
                                        for name in ("left", "right")], {"out": PortRef("left", "out")})
        wrapped = document.loads(document.dumps(diagram))
        scope = {"kind": "module", "path": "left"}
        port_scope = {"kind": "source", "path": "left/@out"}
        specs = [watch("terminal", "left/calculation/0.state", scope=scope),
                 watch("boundary", "left/@out.state", scope=port_scope, origin="trace_projection")]
        run = execute_observed(wrapped, GOOD, compile_watches(wrapped, specs), run_id="instance-test")
        live = [event for event in run.events if event.origin == "execution"]
        left = next(event for event in live if event.key == "left/calculation/0.transition@1")
        right = next(event for event in live if event.key == "right/calculation/0.transition@1")
        self.assertEqual((left.identity.module_path, right.identity.module_path), (("left",), ("right",)))
        self.assertEqual(left.identity.term_path, (0,))
        self.assertEqual(left.value, right.value)
        self.assertEqual(len({event.identity for event in run.events}), len(run.events))
        boundary = next(event for event in run.events if event.key == "left/@out.state@5")
        self.assertEqual((boundary.identity.module_path, boundary.identity.node, boundary.identity.port),
                         (("left",), None, "out"))
        self.assertEqual(boundary.origin, "trace_projection")
        port_close = next(item for item in run.closures if item.path == "left/@out")
        module_close = next(item for item in run.closures if item.path == "left" and item.kind == "module")
        self.assertLess(boundary.sequence, port_close.sequence)
        self.assertLess(port_close.sequence, module_close.sequence)
        self.assertEqual([finding.verdict for finding in run.findings], [Verdict.VERIFIED, Verdict.VERIFIED])
        self.assertIn(scope, watch_catalog(wrapped)["source_scopes"]["left/@out.state"])

    def test_module_scope_closes_before_a_later_undefined_node(self):
        module = replay_module()
        divide = compile_box("divide", {"x": Q}, "1/x")
        diagram = Diagram({**REPLAY_INPUTS, "x": Q},
                          [ModuleNode("group", module, dict(zip(REPLAY_INPUTS, REPLAY_INPUTS))),
                           Node("undefined", divide, {"x": "x"})], PortRef("group", "out"))
        path = "group/calculation/0.transition"
        scope = {"kind": "module", "path": "group"}
        specs = [watch("uncertain", path, "parity_residue", frame="parity_residue"),
                 watch("identity", path, "carry_identity", scope=scope),
                 watch("derived", path, "parity_residue", frame="parity_residue", scope=scope)]
        run = execute_observed(diagram, {**GOOD, "x": 0}, compile_watches(diagram, specs))
        self.assertEqual(run.status, "undefined")
        self.assertEqual([finding.verdict for finding in run.findings],
                         [Verdict.INDETERMINATE, Verdict.VERIFIED, Verdict.VERIFIED])
        unresolved, derived = run.dependencies
        self.assertEqual(unresolved.status, "missing_prerequisite")
        self.assertEqual((derived.status, derived.premise_watch_id), ("checked_on_selected_events", "identity"))
        self.assertEqual(derived.scope_selector.path, "group")
        self.assertEqual(derived.checks[0].event_key, "group/calculation/0.transition@5")
        self.assertEqual(derived.evidence_kind, "finite_rule_check")

    def test_module_does_not_close_if_its_last_child_aborts(self):
        module = replay_module()
        diagram = Diagram(REPLAY_INPUTS, [ModuleNode("group", module, dict(zip(REPLAY_INPUTS, REPLAY_INPUTS)))],
                          PortRef("group", "out"))
        path = "group/calculation/0.transition"
        watches = compile_watches(diagram, [watch("descent", path, "strict_descent", quantifier="all",
                                                scope={"kind": "module", "path": "group"})])
        run = execute_observed(diagram, {**GOOD, "a": (1, 2), "k": 2}, watches)
        self.assertEqual(run.status, "undefined")
        self.assertNotIn("module", {closure.kind for closure in run.closures})
        self.assertEqual(run.findings[0].verdict, Verdict.DID_NOT_HOLD)
        self.assertEqual(run.findings[0].first_counterexample.event.value, (7, 11, 1))

    def test_cancellation_preserves_nested_prefix_and_live_sink_failure_is_passive(self):
        diagram = formula_diagram("collatz_result(collatz_trace(n, k))", {"n": ODD, "k": NAT})
        inputs = {"n": 7, "k": 5}
        watches = compile_watches(diagram)
        delivered = []

        def cancel_after_transition(value=None):
            if value == 11 and any(isinstance(item, Event) and item.key == "calculation/0.transition@1"
                                   for item in delivered):
                raise RunCancelled("test stop")

        interrupted = execute_observed(diagram, inputs, watches, checkpoint=cancel_after_transition,
                                       on_event=delivered.append)
        self.assertEqual(interrupted.status, "cancelled")
        self.assertIn("calculation/0.transition@1", {event.key for event in delivered if isinstance(event, Event)})
        self.assertNotIn("calculation/0", {item.path for item in delivered if isinstance(item, ScopeClosure)})
        self.assertNotIn(Verdict.VERIFIED, {finding.verdict for finding in interrupted.findings})

        def interrupted_delivery(_):
            raise OSError("test disconnect")

        complete = execute_observed(diagram, inputs, watches, on_event=interrupted_delivery)
        self.assertEqual((complete.status, complete.result), ("completed", 1))
        self.assertEqual(complete.sink_error, "OSError: test disconnect")
        self.assertIn(Verdict.VERIFIED, {finding.verdict for finding in complete.findings})

    def test_retention_keeps_scope_closure_separate_from_complete_coverage(self):
        diagram = formula_diagram("collatz_result(collatz_replay(n, a, k))")
        delivered = []
        specs = [watch("scope", "calculation/0.state", scope={"kind": "source", "path": "calculation/0"})]
        run = execute_observed(diagram, GOOD, compile_watches(diagram, specs), event_limit=1,
                               on_event=delivered.append)
        self.assertEqual((run.status, run.result), ("completed", 1))
        self.assertEqual(len(run.events), 1)
        self.assertEqual(len([item for item in delivered if isinstance(item, Event)]), 1)
        self.assertIn("calculation/0", {item.path for item in run.closures})
        self.assertGreater(run.dropped_events, 0)
        self.assertIs(run.findings[0].verdict, Verdict.INDETERMINATE)
        self.assertFalse(run.findings[0].coverage.scope_complete)

    def test_boundary_projections_cannot_consume_comparable_witness_retention(self):
        flat = formula_diagram("identity(collatz_replay(n, a, k))")
        module = replay_module()
        nested = Diagram(REPLAY_INPUTS, [ModuleNode("group", module, dict(zip(REPLAY_INPUTS, REPLAY_INPUTS)))],
                         PortRef("group", "out"))
        source = "calculation/0.transition"
        flat_spec = watch("descent", source, "strict_descent", quantifier="all")
        nested_spec = {**flat_spec, "source": f"group/{source}"}
        boundary_spec = watch("boundary", "group/@out.state")
        before = execute_observed(flat, GOOD, compile_watches(flat, [flat_spec]), event_limit=7)
        after = execute_observed(nested, GOOD, compile_watches(nested, [nested_spec, boundary_spec]),
                                 event_limit=7, boundary_limit=1)
        self.assertEqual(before.result, after.result)
        comparable = [(event.key.removeprefix("group/"), event.value) for event in after.events
                      if event.identity.component not in ("module_input", "module_output")]
        self.assertEqual(comparable, [(event.key, event.value) for event in before.events])
        self.assertEqual(before.dropped_events, after.dropped_events)
        self.assertEqual(before.dropped_boundary_events, 0)
        self.assertGreater(after.dropped_boundary_events, 0)
        self.assertIs(after.findings[0].verdict, Verdict.DID_NOT_HOLD)
        self.assertEqual(after.findings[0].first_counterexample.event.key,
                         "group/calculation/0.transition@1")
        self.assertIs(after.findings[1].verdict, Verdict.INDETERMINATE)
        self.assertEqual(after.findings[1].coverage.matched, 6)
        self.assertEqual(watch_catalog(nested, limit=6)["default_selection"]["included_sources"],
                         ["group/calculation/0"])

    def test_exact_zero_watch_is_a_finite_property_of_the_selected_value(self):
        diagram = formula_diagram("x*x-1", {"x": Q})
        watches = compile_watches(diagram, [watch("zero", "calculation", "zero")])
        for inputs, verdict, value in (({"x": 1}, Verdict.VERIFIED, 0),
                                       ({"x": Fraction(3, 2)}, Verdict.DID_NOT_HOLD, Fraction(5, 4))):
            with self.subTest(verdict=verdict):
                run = execute_observed(diagram, inputs, watches)
                finding = run.findings[0]
                self.assertIs(finding.verdict, verdict)
                self.assertEqual(finding.evidence[0].event.value, value)
                self.assertEqual(finding.evidence_kind, "finite_observation")

    def test_scope_and_frame_contracts_reject_wrong_path_or_transport(self):
        diagram = formula_diagram("collatz_result(collatz_replay(n, a, k))")
        spec = watch("first", "calculation/0.state", scope={"kind": "source", "path": "calculation/0"})
        with self.assertRaisesRegex(ValueError, "requires watch schema 2"):
            compile_watches(diagram, [{**spec, "schema": 1}])
        with self.assertRaisesRegex(ValueError, "scope does not contain"):
            compile_watches(diagram, [{**spec, "scope": {"kind": "source", "path": "calculation"}}])
        with self.assertRaisesRegex(ValueError, "scope does not contain"):
            compile_watches(diagram, [{**spec, "scope": {"kind": "module", "path": "calculation"}}])
        watched, = compile_watches(diagram, [spec])
        malformed_frame = replace(watched.frame, transport=lambda _: True)
        run = execute_observed(diagram, GOOD, [replace(watched, frame=malformed_frame)])
        finding = run.findings[0]
        self.assertIs(finding.verdict, Verdict.INDETERMINATE)
        self.assertIn("declared result sort", finding.evidence[0].note)


if __name__ == "__main__":
    unittest.main()
