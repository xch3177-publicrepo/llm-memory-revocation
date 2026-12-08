"""Behavioral safety tests for the additive, zero-model commit probe."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import commit_epoch_probe as probe


class CommitEpochProbeTests(unittest.TestCase):
    def test_controlled_schedules_include_failures_and_useful_successes(self):
        rows = {r["name"]: r for r in probe.named_scenarios()}
        self.assertEqual(len(rows), 13)
        self.assertTrue(all(r["pass"] for r in rows.values()))
        self.assertEqual(rows["unsafe_check"]["state"]["lookup_hit"], "memory:pending")
        self.assertEqual(rows["unsafe_registration"]["state"]["stale"], ["memory:pending"])
        self.assertIsNone(rows["atomic_check"]["state"]["lookup_hit"])
        self.assertEqual(rows["clean_no_revocation"]["state"]["lookup_hit"], "memory:clean")
        for name in ("atomic_check", "atomic_registration"):
            actions = [e["action"] for e in rows[name]["events"]]
            self.assertLess(actions.index("revocation_attempt"), actions.index("publish"))
            self.assertLess(actions.index("publish"), actions.index("revoke"))

    def test_all_eight_legal_orders_have_expected_reference_outcome(self):
        rows = probe.enumerated_schedules()
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum(r["mode"] == "atomic" for r in rows), 3)
        self.assertEqual(sum(not r["reference_match"] for r in rows), 2)
        self.assertTrue(all(r["pass"] for r in rows))
        self.assertTrue(all(not step["state"]["stale"] for r in rows if r["mode"] == "atomic"
                            for step in r["states"]))

    def test_reverse_index_defect_is_detected_by_independent_oracle(self):
        store = probe.new_store()
        store.commit(store.capture("m", ["source:a"]))
        # Mutation control: an empty traversal simulates a dropped reverse edge.
        with mock.patch.object(store.graph, "descendants", return_value=set()):
            store.revoke("source:a")
        self.assertEqual(store.snapshot()["stale"], ["m"])

    def test_epoch_validation_defect_is_detected_even_after_reactivation(self):
        store = probe.new_store()
        candidate = store.capture("m", ["source:a"])
        store.revoke("source:a")
        store.reactivate_source("source:a")
        with mock.patch.object(store, "_eligible", return_value=True):
            self.assertTrue(store.commit(candidate))
        self.assertEqual(store.snapshot()["stale"], ["m"])

    def test_diamond_fanin_preserves_independent_memory(self):
        store = probe.new_store()
        for name, deps in [("left", ["source:a"]), ("right", ["source:a", "source:b"]),
                           ("join", ["left", "right"]), ("clean", ["source:independent"])]:
            self.assertTrue(store.commit(store.capture(name, deps)))
        affected = store.revoke("source:a")
        self.assertEqual(affected, {"source:a", "left", "right", "join"})
        self.assertEqual(store.snapshot()["live"], ["clean"])
        self.assertEqual(store.snapshot()["stale"], [])

    def test_missing_revoked_and_empty_dependencies_do_not_publish(self):
        store = probe.new_store()
        self.assertIsNone(store.capture("missing", ["unknown"]))
        store.revoke("source:a")
        self.assertIsNone(store.capture("revoked", ["source:a"]))
        self.assertFalse(store.commit(None))
        with self.assertRaises(ValueError):
            store.capture("empty", [])
        self.assertEqual(store.snapshot()["live"], [])

    def test_existing_node_identity_cannot_be_reused(self):
        store = probe.new_store()
        candidate = store.capture("m", ["source:a"])
        self.assertTrue(store.commit(candidate))
        with self.assertRaises(ValueError):
            store.commit(candidate)

    def test_output_has_raw_traces_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "new-run"
            summary = probe.run(output)
            self.assertTrue(summary["all_expected_outcomes"])
            self.assertEqual(summary["model_calls"], 0)
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertIn("scripts/state.py", manifest["source_sha256"])
            before = {p.name: p.read_bytes() for p in output.iterdir()}
            with self.assertRaises(FileExistsError):
                probe.run(output)
            self.assertEqual(before, {p.name: p.read_bytes() for p in output.iterdir()})


if __name__ == "__main__":
    unittest.main()
