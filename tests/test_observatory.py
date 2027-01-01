"""Versioned watch bindings, chronology, and scoped rule controls."""

from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import patch

from mathloom.budget import ResourceLimit, RunCancelled, request_budget
from mathloom.core import CARRY, NAT, ODD, TRACE, Trace
from mathloom.document import loads
from mathloom.graph import Diagram, Node
from mathloom.infer import compile_box
from mathloom.observe import Verdict, compile_watches, execute_observed, watch_catalog


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "collatz.json"


def spec(predicate, *, id_=None, source="trace.transition", frame="native", quantifier="all"):
    return {"schema": 1, "id": id_ or predicate, "source": source, "predicate": predicate,
            "frame": frame, "quantifier": quantifier}


class DeclarativeObservatory(unittest.TestCase):
    def setUp(self):
        self.diagram = loads(EXAMPLE.read_text(encoding="utf-8"))
        self.inputs = {"n": 7, "a": (1, 1, 2, 3, 4), "k": 5}

    def run_example(self, specs=None, **options):
        return execute_observed(self.diagram, self.inputs, compile_watches(self.diagram, specs), **options)

    def test_catalog_and_strict_typed_binding(self):
        source_sorts = watch_catalog(self.diagram)["sources"]
        self.assertEqual(source_sorts["trace.transition"], "CollatzTransition")
        self.assertEqual(source_sorts["trace.state"], ODD)
        self.assertEqual(source_sorts["a"], CARRY)
        for invalid in (
            spec("one", source="trace.spectrum"),
            spec("one", source="trace.state", frame="__import__"),
            spec("lambda: True"),
            {**spec("strict_descent"), "schema": True},
            {**spec("strict_descent"), "unexpected": None},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                compile_watches(self.diagram, [invalid])
        for invalid in (spec("one"), spec("parity_residue"), spec("one", frame="mod3")):
            with self.subTest(invalid=invalid), self.assertRaises(TypeError):
                compile_watches(self.diagram, [invalid])
        with self.assertRaisesRegex(ValueError, "duplicate watch ID"):
            compile_watches(self.diagram, [spec("strict_descent")] * 2)

    def test_chronology_and_complete_values(self):
        run = self.run_example()
        self.assertEqual((run.status, run.result), ("completed", 1))
        events = {event.key: event for event in run.events}
        self.assertEqual(len(events), len(run.events))
        self.assertEqual([event.ordinal for event in run.events], list(range(len(run.events))))
        self.assertLess(events["trace.state@0"].ordinal, events["trace.transition@1"].ordinal)
        self.assertLess(events["trace.transition@1"].ordinal, events["trace.transition@5"].ordinal)
        self.assertLess(events["trace.transition@5"].ordinal, events["trace"].ordinal)
        self.assertLess(events["trace"].ordinal, events["output"].ordinal)
        self.assertEqual(events["trace.transition@1"].origin, "execution")
        self.assertEqual(run.values["trace"], Trace((7, 11, 17, 13, 5, 1), self.inputs["a"]))
        self.assertEqual(self.run_example([]).findings, ())

    def test_default_groups_are_bounded_and_omissions_are_explicit(self):
        diagram = Diagram({name: TRACE for name in ("z", "a", "b")}, [], "z")
        catalog = watch_catalog(diagram, limit=16)
        self.assertEqual(catalog["default_selection"], {
            "limit": 16, "included_sources": ["z", "a"], "omitted_sources": ["b"],
        })
        watches = compile_watches(diagram, limit=16)
        self.assertEqual(len(watches), 12)
        self.assertEqual({watch.source.partition(".")[0] for watch in watches}, {"z", "a"})
        with self.assertRaisesRegex(ValueError, "at most 0"):
            compile_watches(diagram, [spec("one", source="b.state")], limit=0)

    def test_raw_projection_and_witness_keep_distinct_semantics(self):
        findings = {finding.property_id: finding for finding in self.run_example().findings}
        descent = findings["strict_descent"]
        self.assertEqual(descent.first_counterexample.event.value, (7, 11, 1))
        self.assertEqual(descent.first_counterexample.event.key, "trace.transition@1")
        self.assertEqual(descent.verdict, Verdict.DID_NOT_HOLD)
        mod3 = findings["nonzero"]
        self.assertEqual((mod3.evidence[0].event.value, mod3.evidence[0].transported), (7, 1))
        self.assertEqual(mod3.frame_provenance.information_loss, "many-to-one")
        self.assertEqual(mod3.frame_provenance.output_sort, "ResidueModulo3")
        self.assertEqual(mod3.evidence_kind, "finite_observation")
        self.assertEqual(mod3.verdict, Verdict.VERIFIED)

    def test_projected_trace_records_provenance_without_live_evaluation(self):
        trace = Trace((7, 11), (1,))
        diagram = Diagram({"saved": TRACE}, [], "saved")
        watches = compile_watches(diagram, [
            {**spec("strict_descent", id_="live", source="saved.transition"), "origin": "execution"},
            {**spec("strict_descent", id_="projected", source="saved.transition"), "origin": "trace_projection"},
        ])
        run = execute_observed(diagram, {"saved": trace}, watches)
        self.assertEqual(run.result, trace)
        self.assertEqual(run.events[0].origin, "completed_value")
        self.assertTrue(all(event.origin == "trace_projection" for event in run.events[1:]))
        self.assertEqual(run.findings[0].verdict, Verdict.INDETERMINATE)
        self.assertEqual(run.findings[1].verdict, Verdict.DID_NOT_HOLD)

    def test_failed_replay_retains_accepted_prefix_events(self):
        self.inputs.update(a=(1, 2), k=2)
        run = self.run_example()
        self.assertEqual(run.status, "undefined")
        self.assertIn("invalid carry", run.error)
        self.assertNotIn("trace", run.values)
        self.assertEqual([event.key for event in run.events if event.origin == "execution"],
                         ["trace.state@0", "trace.state@1", "trace.carry@1", "trace.transition@1"])
        findings = {finding.property_id: finding for finding in run.findings}
        self.assertEqual(findings["positive_odd"].verdict, Verdict.INDETERMINATE)
        self.assertEqual(findings["strict_descent"].verdict, Verdict.DID_NOT_HOLD)
        self.assertEqual(findings["one"].verdict, Verdict.INDETERMINATE)
        self.assertIsNone(findings["one"].first_counterexample)
        self.assertEqual(run.dependencies[0].status, "scope_incomplete")
        self.assertIs(run.dependencies[0].checks[0].agrees, True)

    def test_invalid_huge_carry_is_rejected_before_exponentiation(self):
        self.inputs.update(a=(10 ** 100,), k=1)
        run = self.run_example()
        self.assertEqual(run.status, "undefined")
        self.assertIn("invalid carry", run.error)
        self.assertEqual([event.key for event in run.events if event.origin == "execution"],
                         ["trace.state@0"])

    def test_large_seed_and_carry_remain_exact(self):
        seed = (2 ** 200 - 1) // 3
        self.inputs.update(n=seed, a=(200,), k=1)
        run = self.run_example()
        self.assertEqual(run.result, 1)
        transition = next(event for event in run.events if event.key == "trace.transition@1")
        self.assertEqual(transition.value, (seed, 1, 200))
        rule = run.dependencies[0]
        self.assertEqual(rule.status, "checked_on_selected_events")
        self.assertEqual(rule.checks[0].derived, (0, 1))

    def test_empty_window_has_no_transition_observations(self):
        self.inputs["k"] = 0
        run = self.run_example()
        self.assertEqual(run.result, 7)
        self.assertEqual(run.dependencies[0].status, "no_observations")
        self.assertEqual(run.dependencies[0].checks, ())
        findings = {finding.property_id: finding for finding in run.findings}
        self.assertEqual(findings["carry_identity"].verdict, Verdict.INDETERMINATE)
        self.assertEqual(findings["one"].first_counterexample.event.key, "trace.state@0")

    def test_cancel_or_budget_in_middle_of_trace_closes_no_successful_scope(self):
        trace = compile_box("trace", {"n": ODD, "k": NAT}, "collatz_trace(n,k)")
        diagram = Diagram({"n": ODD, "k": NAT}, [Node("trace", trace, {"n": "n", "k": "k"})], "trace")
        for kind, status in ((RunCancelled, "cancelled"), (ResourceLimit, "budget_exceeded")):
            with self.subTest(status=status):
                def stop_on_second_step(value=None):
                    if value == 11:
                        raise kind(status)

                run = execute_observed(diagram, {"n": 7, "k": 5}, compile_watches(diagram),
                                       checkpoint=stop_on_second_step)
                self.assertEqual(run.status, status)
                self.assertIn("trace.transition@1", {event.key for event in run.events})
                self.assertNotIn("trace.transition@2", {event.key for event in run.events})
                self.assertNotIn("trace", run.values)
                self.assertIn(Verdict.DID_NOT_HOLD, {finding.verdict for finding in run.findings})
                self.assertNotIn(Verdict.VERIFIED, {finding.verdict for finding in run.findings})

    def test_trace_component_limit_stops_before_retaining_an_oversized_value(self):
        trace = compile_box("trace", {"n": ODD, "k": NAT}, "collatz_trace(n,k)")
        diagram = Diagram({"n": ODD, "k": NAT}, [Node("trace", trace, {"n": "n", "k": "k"})], "trace")
        with patch("mathloom.budget.MAX_ITEMS", 14), request_budget():
            run = execute_observed(diagram, {"n": 1, "k": 6}, compile_watches(diagram))
        self.assertEqual(run.status, "budget_exceeded")
        keys = {event.key for event in run.events}
        self.assertIn("trace.transition@5", keys)
        self.assertNotIn("trace.transition@6", keys)
        self.assertNotIn("trace", run.values)
        self.assertNotIn(Verdict.VERIFIED, {finding.verdict for finding in run.findings})

    def test_retention_is_passive_and_limited_scope_is_explicit(self):
        run = self.run_example(event_limit=7)
        self.assertEqual((run.status, run.result), ("completed", 1))
        self.assertEqual(len(run.events), 7)
        self.assertGreater(run.dropped_events, 0)
        findings = {finding.property_id: finding for finding in run.findings}
        self.assertFalse(findings["one"].coverage.scope_complete)
        self.assertEqual(findings["one"].coverage.matched, 6)
        self.assertEqual(findings["one"].verdict, Verdict.INDETERMINATE)
        self.assertEqual(findings["strict_descent"].verdict, Verdict.DID_NOT_HOLD)
        self.assertEqual(run.dependencies[0].status, "scope_incomplete")

    def test_rule_requires_aligned_prerequisite(self):
        parity = spec("parity_residue", frame="parity_residue", quantifier="terminal")
        incomplete = self.run_example([spec("carry_identity"), parity])
        self.assertEqual(incomplete.dependencies[0].status, "missing_prerequisite")
        self.assertEqual(incomplete.findings[-1].verdict, Verdict.VERIFIED)
        aligned = self.run_example([spec("carry_identity", quantifier="terminal"), parity])
        rule = aligned.dependencies[0]
        self.assertEqual(rule.status, "checked_on_selected_events")
        self.assertEqual(rule.premise_watch_id, "carry_identity")
        self.assertEqual(len(rule.checks), 1)
        self.assertEqual(rule.checks[0].event_key, "trace.transition@5")
        self.assertEqual(rule.checks[0].derived, (0, 1))
        self.assertEqual(rule.checks[0].derived, rule.checks[0].measured)

    def test_mutated_relation_is_refuted_without_changing_result(self):
        identity, parity = compile_watches(self.diagram, [spec("carry_identity"),
                                                         spec("parity_residue", frame="parity_residue")])
        mutation = replace(parity, predicate=lambda value: value[1] == (2 if value[0] == 0 else 1))
        run = execute_observed(self.diagram, self.inputs, [identity, mutation])
        self.assertEqual(run.result, 1)
        self.assertEqual(run.findings[-1].verdict, Verdict.DID_NOT_HOLD)
        self.assertEqual(run.dependencies[0].status, "conflict")
        self.assertEqual(run.dependencies[0].checks[0].event_key, "trace.transition@1")

    def test_rule_detects_transport_mutation_even_when_predicate_still_holds(self):
        identity, parity = compile_watches(self.diagram, [spec("carry_identity"),
                                                         spec("parity_residue", frame="parity_residue")])
        wrong_frame = replace(parity.frame, transport=lambda event: (1 - event[2] % 2, -event[1] % 3))
        run = execute_observed(self.diagram, self.inputs, [identity, replace(parity, frame=wrong_frame)])
        self.assertEqual(run.result, 1)
        self.assertEqual(run.findings[-1].verdict, Verdict.VERIFIED)
        rule = run.dependencies[0]
        self.assertEqual(rule.status, "conflict")
        self.assertEqual((rule.checks[0].derived, rule.checks[0].measured), ((1, 2), (0, 1)))

    def test_unverified_premise_never_confirms_derivation(self):
        identity, parity = compile_watches(self.diagram, [spec("carry_identity"),
                                                         spec("parity_residue", frame="parity_residue")])
        run = execute_observed(self.diagram, self.inputs, [replace(identity, predicate=lambda _: None), parity])
        self.assertEqual(run.findings[-1].verdict, Verdict.VERIFIED)
        rule = run.dependencies[0]
        self.assertEqual(rule.status, "prerequisite_unverified")
        self.assertTrue(all(check.derived is None for check in rule.checks))


if __name__ == "__main__":
    unittest.main()
