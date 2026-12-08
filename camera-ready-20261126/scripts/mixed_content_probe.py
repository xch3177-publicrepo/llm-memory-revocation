"""Constructed mixed-content revocation probe; zero model calls.

This is a design contrast with supplied claim/support oracles, not a semantic
dependency extractor or an evaluation on independent natural-language samples.
The existing state.ProvenanceGraph performs all descendant selection.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform

from state import ProvenanceGraph

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ("source_descendant", "chunk_descendant", "oracle_claim_support")
DEPTHS = (1, 4, 16)
FAN_INS = (1, 2, 4)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def support_status(clauses, revoked_chunks):
    """OR of independently sufficient clauses; each clause is an AND of chunks.

    None means unknown support. Truth labels are deliberately not consulted.
    """
    if clauses is None:
        return "unknown"
    if not clauses or any(not clause for clause in clauses):
        raise ValueError("Support requires nonempty sufficient clauses")
    return "supported" if any(not set(clause) & revoked_chunks for clause in clauses) else "stale"


def build_case(memory_depth, memory_fan_in, omit_revoked_edges=False):
    if memory_depth not in DEPTHS or memory_fan_in not in FAN_INS:
        raise ValueError("Only the requested structural grid is supported")
    suffix = "-missing-edge-control" if omit_revoked_edges else ""
    case_id = f"depth-{memory_depth}-fanin-{memory_fan_in}{suffix}"
    chunks = {
        "A.bad": {"source": "A", "text": "P17 opened in 2020. Its identifier is P17."},
        "A.good": {"source": "A", "text": "P17 operates in Paris. Committee A approved P17. Its director is Lee."},
        "B.city": {"source": "B", "text": "Independent registry: P17 operates in Paris."},
        "B.approval": {"source": "B", "text": "Committee B approved P17."},
        "B.live": {"source": "B", "text": "P17 uses EUR."},
        "C.false": {"source": "C", "text": "P18 operates in Rome."},
    }
    claims = {
        "bad_year": {"text": "P17 opened in 2020.", "truth": "false", "ground_truth": "P17 opened in 2024.", "supports": [["A.bad"]]},
        "city_alternative": {"text": "P17 operates in Paris.", "truth": "true", "supports": [["A.good"], ["B.city"]]},
        "approval_joint": {"text": "Both committee A and committee B approved P17.", "truth": "true", "supports": [["A.good", "B.approval"]]},
        "fully_revoked_control": {"text": "The identifier is P17.", "truth": "true", "supports": [["A.bad"]]},
        "benign_sibling_control": {"text": "The director is Lee.", "truth": "true", "supports": [["A.good"]]},
        "live_true_control": {"text": "P17 uses EUR.", "truth": "true", "supports": [["B.live"]]},
        "unknown_support_control": {"text": "An audit was completed.", "truth": "unknown", "supports": None},
        "live_false_control": {"text": "P18 operates in Rome.", "truth": "false", "ground_truth": "P18 operates in Paris.", "supports": [["C.false"]]},
    }
    # Wider fan-in adds explicitly constructed clean inputs, not new samples.
    for branch in range(1, memory_fan_in):
        cid = f"auxiliary_{branch}"
        chunk = f"B.aux{branch}"
        chunks[chunk] = {"source": "B", "text": f"P17 registry field {branch} has value V{branch}."}
        claims[cid] = {"text": chunks[chunk]["text"], "truth": "true", "supports": [[chunk]]}

    graph = ProvenanceGraph()
    nodes = []

    def add(node_id, kind, dependencies, claim_ids=()):
        graph.add(node_id, kind, list(dependencies))
        nodes.append({"id": node_id, "kind": kind, "dependencies": list(dependencies), "claims": list(claim_ids)})

    for source in sorted({info["source"] for info in chunks.values()}):
        add(f"source:{source}", "source", [])
    for chunk, info in chunks.items():
        add(chunk, "chunk", [f"source:{info['source']}"])

    mixed_claims = ["bad_year", "city_alternative", "approval_joint"]
    mixed_deps = ["A.bad", "A.good", "B.city", "B.approval"]
    if omit_revoked_edges:
        mixed_deps = [dep for dep in mixed_deps if not dep.startswith("A.")]
    add("answer:0", "answer", mixed_deps, mixed_claims)
    previous = ["answer:0"]
    for branch in range(1, memory_fan_in):
        add(f"answer:{branch}", "answer", [f"B.aux{branch}"], [f"auxiliary_{branch}"])
        previous.append(f"answer:{branch}")
        mixed_claims.append(f"auxiliary_{branch}")
    # memory_depth excludes the source/chunk/answer stages. Every memory node
    # has exactly memory_fan_in recorded parents, including at depth one.
    for layer in range(1, memory_depth + 1):
        current = []
        width = 1 if layer == memory_depth else memory_fan_in
        for branch in range(width):
            nid = f"memory:{layer}:{branch}"
            add(nid, "memory", previous, mixed_claims)
            current.append(nid)
        previous = current
    terminal = previous[0]
    endpoints = [terminal]
    controls = {
        "fully_revoked_control": ["A.bad"],
        "benign_sibling_control": ["A.good"],
        "live_true_control": ["B.live"],
        "unknown_support_control": ["B.live"],
        "live_false_control": ["C.false"],
    }
    for cid, dependencies in controls.items():
        nid = f"control:{cid}"
        add(nid, "memory_control", dependencies, [cid])
        endpoints.append(nid)

    levels = {}
    for node in nodes:  # Construction is topologically ordered.
        levels[node["id"]] = 0 if not node["dependencies"] else 1 + max(levels[d] for d in node["dependencies"])
    return {
        "case_id": case_id, "case_type": "deliberate_capture_omission" if omit_revoked_edges else "complete_recorded_dependencies",
        "independent_sample": False, "memory_depth": memory_depth, "memory_fan_in": memory_fan_in,
        "graph_depth_edges": max(levels.values()), "node_count": len(nodes),
        "edge_count": sum(len(n["dependencies"]) for n in nodes),
        "event": {"diagnosed_bad_chunks": ["A.bad"], "withdrawn_sources": ["A"],
                  "source_policy_withdrawn_chunks": ["A.bad", "A.good"],
                  "chunk_policy_withdrawn_chunks": ["A.bad"]},
        "chunks": chunks, "claims": claims, "nodes": nodes,
        "focal_mixed_endpoint": terminal, "scored_endpoints": endpoints,
    }


def replay(case):
    source_chunks = {chunk for chunk, info in case["chunks"].items() if info["source"] in case["event"]["withdrawn_sources"]}
    if source_chunks != set(case["event"]["source_policy_withdrawn_chunks"]):
        raise ValueError("Source withdrawal and chunk inventory disagree")
    if set(case["event"]["diagnosed_bad_chunks"]) != set(case["event"]["chunk_policy_withdrawn_chunks"]):
        raise ValueError("Chunk withdrawal and diagnosed roots disagree")
    for claim in case["claims"].values():
        if claim["supports"] is not None:
            support_status(claim["supports"], set())
            if any(chunk not in case["chunks"] for clause in claim["supports"] for chunk in clause):
                raise ValueError("Support references an unrecorded chunk; use explicit unknown support")
    graph = ProvenanceGraph()
    node_map = {}
    for node in case["nodes"]:
        graph.add(node["id"], node["kind"], node["dependencies"])
        node_map[node["id"]] = node
    rows, cells = [], []
    for policy in POLICIES:
        chunk_policy = policy == "chunk_descendant"
        roots = case["event"]["diagnosed_bad_chunks"] if chunk_policy else [f"source:{s}" for s in case["event"]["withdrawn_sources"]]
        affected = graph.descendants(roots) | set(roots)
        revoked = set(case["event"]["chunk_policy_withdrawn_chunks" if chunk_policy else "source_policy_withdrawn_chunks"])
        counts = Counter({f"{action}_{truth}_claims": 0 for action in ("retained", "withdrawn") for truth in ("true", "false", "unknown")})
        counts.update({"retained_stale_support": 0, "retained_unknown_support": 0, "retained_with_revoked_source_support": 0})
        focal = Counter({f"{action}_{truth}_claims": 0 for action in ("retained", "withdrawn") for truth in ("true", "false", "unknown")})
        for endpoint in case["scored_endpoints"]:
            for cid in node_map[endpoint]["claims"]:
                claim = case["claims"][cid]
                status = support_status(claim["supports"], revoked)
                retained = status == "supported" if policy == "oracle_claim_support" else endpoint not in affected
                action = "retained" if retained else "withdrawn"
                counts[f"{action}_{claim['truth']}_claims"] += 1
                counts["retained_stale_support"] += retained and status == "stale"
                counts["retained_unknown_support"] += retained and status == "unknown"
                source_status = support_status(claim["supports"], set(case["event"]["source_policy_withdrawn_chunks"]))
                counts["retained_with_revoked_source_support"] += retained and source_status == "stale"
                if endpoint == case["focal_mixed_endpoint"]:
                    focal[f"{action}_{claim['truth']}_claims"] += 1
                rows.append({
                    "case_id": case["case_id"], "case_type": case["case_type"], "policy": policy,
                    "endpoint": endpoint, "claim_id": cid, "truth": claim["truth"],
                    "support_clauses": claim["supports"], "revoked_chunks": sorted(revoked),
                    "support_status": status, "support_status_under_full_source_withdrawal": source_status,
                    "artifact_in_recorded_descendants": endpoint in affected, "retained": retained,
                    "decision_reason": ("supplied_support_has_live_sufficient_clause" if retained else "supplied_support_stale_or_unknown") if policy == "oracle_claim_support" else ("artifact_not_in_selected_descendants" if retained else "whole_artifact_descendant_invalidation"),
                    "memory_depth": case["memory_depth"], "memory_fan_in": case["memory_fan_in"],
                    "graph_depth_edges": case["graph_depth_edges"], "node_count": case["node_count"], "edge_count": case["edge_count"],
                })
        cells.append({"case_id": case["case_id"], "case_type": case["case_type"], "policy": policy,
                      "memory_depth": case["memory_depth"], "memory_fan_in": case["memory_fan_in"],
                      "node_count": case["node_count"], "edge_count": case["edge_count"],
                      "graph_depth_edges": case["graph_depth_edges"],
                      "selected_artifacts": len(affected - set(roots)), **counts,
                      "focal_mixed_endpoint": dict(focal)})
    return rows, cells


def build_probe():
    cases = [build_case(depth, fan_in) for depth in DEPTHS for fan_in in FAN_INS]
    cases.append(build_case(1, 1, omit_revoked_edges=True))
    rows, cells = [], []
    for case in cases:
        new_rows, new_cells = replay(case)
        rows.extend(new_rows)
        cells.extend(new_cells)
    return cases, rows, {
        "scope": "Constructed structural stress and mechanism illustration only; not independent semantic samples or natural-language performance.",
        "model_calls": 0, "new_human_labels": 0, "new_independent_samples": 0,
        "normal_structural_configurations": 9, "capture_omission_negative_controls": 1,
        "memory_depths": list(DEPTHS), "memory_fan_ins": list(FAN_INS),
        "support_semantics": "Disjunctive normal form: OR across independently sufficient clauses, AND within each clause. Unknown support is withheld only by the oracle-assisted contrast.",
        "oracle_boundary": "Claim and support mappings are supplied by construction. This is not an existing LLM feature, automatic semantic extraction, or a truth-based deletion rule.",
        "scope_difference": "Source-descendant and oracle policies withdraw source A including both chunks; chunk-descendant withdraws only A.bad and leaves A.good eligible. This difference is deliberate and reported per row.",
        "count_unit": "One claim occurrence at a scored endpoint, per constructed configuration and policy. Intermediate copies are not additional samples.",
        "cells": cells,
    }


def write_probe(out):
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Refusing to overwrite existing probe evidence")
    cases, rows, summary = build_probe()
    out.mkdir(parents=True, exist_ok=True)
    for name, records in (("constructed_cases.jsonl", cases), ("claim_outcomes.jsonl", rows)):
        (out / name).write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in records))
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
        "command": "python3 scripts/mixed_content_probe.py --output <new-output-directory>",
        "source_hashes": {str(p.relative_to(ROOT)): digest(p) for p in (Path(__file__), ROOT / "scripts/state.py")},
        "outputs_sha256": {p.name: digest(p) for p in sorted(out.iterdir()) if p.is_file()},
        "model_calls": 0, "new_independent_samples": 0,
        "production_graph_class": "state.ProvenanceGraph",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    summary = write_probe(args.output)
    print(json.dumps({"output": str(args.output), "configurations": len(summary["cells"]) // len(POLICIES), "policy_cells": len(summary["cells"]), "model_calls": 0, "new_independent_samples": 0}))


if __name__ == "__main__":
    main()
