"""Mechanism checks for the constructed mixed-content probe, no model calls."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mixed_content_probe as subject


class MixedContentProbeTests(unittest.TestCase):
    def setUp(self):
        self.case = subject.build_case(1, 1)
        self.rows, self.cells = subject.replay(self.case)

    def outcome(self, policy, claim, rows=None):
        matches = [r for r in (self.rows if rows is None else rows) if r["policy"] == policy and r["claim_id"] == claim]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def test_focal_good_fact_survives_only_supplied_alternative_support(self):
        for policy in ("source_descendant", "chunk_descendant"):
            self.assertFalse(self.outcome(policy, "bad_year")["retained"])
            self.assertFalse(self.outcome(policy, "city_alternative")["retained"])
        self.assertTrue(self.outcome("oracle_claim_support", "city_alternative")["retained"])
        self.assertFalse(self.outcome("oracle_claim_support", "bad_year")["retained"])
        self.assertEqual([r["focal_mixed_endpoint"]["retained_true_claims"] for r in self.cells], [0, 0, 1])

    def test_joint_support_is_not_mistaken_for_alternative_support(self):
        self.assertEqual(subject.support_status([["a"], ["b"]], {"a"}), "supported")
        self.assertEqual(subject.support_status([["a", "b"]], {"a"}), "stale")
        self.assertFalse(self.outcome("oracle_claim_support", "approval_joint")["retained"])
        changed = copy.deepcopy(self.case)
        changed["claims"]["city_alternative"]["supports"] = [["A.good", "B.city"]]
        rows, _ = subject.replay(changed)
        self.assertFalse(self.outcome("oracle_claim_support", "city_alternative", rows)["retained"])

    def test_same_full_source_scope_for_source_and_oracle_policies(self):
        source = self.outcome("source_descendant", "city_alternative")
        oracle = self.outcome("oracle_claim_support", "city_alternative")
        chunk = self.outcome("chunk_descendant", "city_alternative")
        self.assertEqual(source["revoked_chunks"], oracle["revoked_chunks"])
        self.assertEqual(source["revoked_chunks"], ["A.bad", "A.good"])
        self.assertEqual(chunk["revoked_chunks"], ["A.bad"])
        self.assertTrue(self.outcome("chunk_descendant", "benign_sibling_control")["retained"])
        self.assertFalse(self.outcome("source_descendant", "benign_sibling_control")["retained"])
        self.assertFalse(self.outcome("oracle_claim_support", "benign_sibling_control")["retained"])

    def test_clean_and_fully_revoked_controls(self):
        for policy in subject.POLICIES:
            self.assertTrue(self.outcome(policy, "live_true_control")["retained"])
            self.assertFalse(self.outcome(policy, "fully_revoked_control")["retained"])

    def test_oracle_does_not_read_truth_to_delete_false_claims(self):
        for policy in subject.POLICIES:
            self.assertTrue(self.outcome(policy, "live_false_control")["retained"])
        changed = copy.deepcopy(self.case)
        changed["claims"]["city_alternative"]["truth"] = "false"
        changed["claims"]["bad_year"]["truth"] = "true"
        rows, _ = subject.replay(changed)
        original = {(r["policy"], r["claim_id"]): r["retained"] for r in self.rows}
        self.assertEqual(original, {(r["policy"], r["claim_id"]): r["retained"] for r in rows})

    def test_unknown_support_is_explicit_and_oracle_fails_closed(self):
        for policy in ("source_descendant", "chunk_descendant"):
            row = self.outcome(policy, "unknown_support_control")
            self.assertTrue(row["retained"])
            self.assertEqual(row["support_status"], "unknown")
        self.assertFalse(self.outcome("oracle_claim_support", "unknown_support_control")["retained"])
        for invalid in ([], [[]]):
            with self.assertRaises(ValueError):
                subject.support_status(invalid, set())

    def test_capture_omission_control_exposes_stale_live_claims(self):
        case = subject.build_case(1, 1, omit_revoked_edges=True)
        rows, cells = subject.replay(case)
        for policy in ("source_descendant", "chunk_descendant"):
            row = self.outcome(policy, "bad_year", rows)
            self.assertTrue(row["retained"])
            self.assertEqual(row["support_status"], "stale")
        self.assertFalse(self.outcome("oracle_claim_support", "bad_year", rows)["retained"])
        self.assertEqual([r["retained_stale_support"] for r in cells], [2, 1, 0])

    def test_requested_grid_depth_fanin_and_no_independent_sample_inflation(self):
        cases, rows, summary = subject.build_probe()
        normal = [c for c in cases if c["case_type"] == "complete_recorded_dependencies"]
        self.assertEqual({(c["memory_depth"], c["memory_fan_in"]) for c in normal}, {(d, f) for d in (1, 4, 16) for f in (1, 2, 4)})
        self.assertEqual(len(cases), 10)
        self.assertEqual(len(summary["cells"]), 30)
        self.assertEqual(summary["new_independent_samples"], 0)
        self.assertEqual(summary["model_calls"], 0)
        for case in normal:
            self.assertEqual(case["graph_depth_edges"], case["memory_depth"] + 2)
            for node in case["nodes"]:
                if node["kind"] == "memory":
                    self.assertEqual(len(node["dependencies"]), case["memory_fan_in"])
            self.assertEqual(case["edge_count"], sum(len(n["dependencies"]) for n in case["nodes"]))
        # Scoring only terminal occurrences avoids counting intermediate copies.
        identities = {(r["case_id"], r["policy"], r["endpoint"], r["claim_id"]) for r in rows}
        self.assertEqual(len(identities), len(rows))

    def test_real_graph_matches_independent_fixed_point_reachability(self):
        self.assertEqual(subject.ProvenanceGraph.__module__, "state")
        cases, rows, _ = subject.build_probe()
        for case in cases:
            for policy in ("source_descendant", "chunk_descendant"):
                reached = {"A.bad"} if policy == "chunk_descendant" else {"source:A"}
                while True:
                    expanded = reached | {n["id"] for n in case["nodes"] if set(n["dependencies"]) & reached}
                    if expanded == reached:
                        break
                    reached = expanded
                for row in rows:
                    if row["case_id"] == case["case_id"] and row["policy"] == policy:
                        self.assertEqual(row["retained"], row["endpoint"] not in reached)

    def test_archive_hashes_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            subject.write_probe(out)
            manifest = json.loads((out / "manifest.json").read_text())
            for name, expected in manifest["outputs_sha256"].items():
                self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), expected)
            before = {p.name: p.read_bytes() for p in out.iterdir()}
            with self.assertRaises(FileExistsError):
                subject.write_probe(out)
            self.assertEqual(before, {p.name: p.read_bytes() for p in out.iterdir()})

    def test_malformed_support_and_revocation_scopes_are_rejected(self):
        changed = copy.deepcopy(self.case)
        changed["event"]["source_policy_withdrawn_chunks"] = ["A.bad"]
        with self.assertRaisesRegex(ValueError, "inventory"):
            subject.replay(changed)
        changed = copy.deepcopy(self.case)
        changed["claims"]["city_alternative"]["supports"] = [["unrecorded"]]
        with self.assertRaisesRegex(ValueError, "unrecorded chunk"):
            subject.replay(changed)


if __name__ == "__main__":
    unittest.main()
