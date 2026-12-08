"""Offline verifier for additive camera-ready evidence, never a provider runner.

Requires Python and NumPy (only the mixed-content graph import needs NumPy).
Accepts a repository or portable bundle root containing scripts/ and evidence/.
Private-fact scoring is independently implemented character-boundary occurrence,
not semantic endorsement, correctness, or truth verification.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

EVIDENCE_PATH = Path("notes/reviews/evidence/2026-11-25-camera-ready")
MODEL = "claude-haiku-4-5-20251001"


class VerificationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise VerificationError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def logical_hash(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def checked_path(base, relative):
    base = Path(base).resolve()
    relative = Path(relative)
    require(not relative.is_absolute(), "Manifest paths must be relative")
    path = (base / relative).resolve()
    require(path.is_relative_to(base), "Manifest path escapes its evidence root")
    return path


def check_hashes(base, mapping):
    require(isinstance(mapping, dict) and mapping, "Empty hash manifest")
    for relative, expected in mapping.items():
        path = checked_path(base, relative)
        require(path.is_file(), f"Required hashed file is missing: {relative}")
        require(sha256(path) == expected, f"SHA-256 mismatch: {relative}")


def evidence_directory(root, name):
    candidates = [Path(root) / EVIDENCE_PATH / name, Path(root) / "evidence" / name, Path(root) / name]
    matches = list(dict.fromkeys(p.resolve() for p in candidates if p.is_dir()))
    require(len(matches) == 1, f"Expected exactly one {name} evidence directory, found {len(matches)}")
    return matches[0]


@contextmanager
def mixed_module(root):
    """Import only the bundled graph and deterministic mixed probe, with no writes."""
    old_state = sys.modules.get("state")
    old_probe = sys.modules.get("_camera_ready_mixed_probe")
    old_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loaded = None
        for name, path in (("state", Path(root) / "scripts/state.py"),
                           ("_camera_ready_mixed_probe", Path(root) / "scripts/mixed_content_probe.py")):
            spec = importlib.util.spec_from_file_location(name, path)
            require(spec is not None and spec.loader is not None, "Cannot load bundled graph/probe")
            loaded = importlib.util.module_from_spec(spec)
            sys.modules[name] = loaded
            spec.loader.exec_module(loaded)
        yield loaded
    finally:
        sys.dont_write_bytecode = old_bytecode
        for name, old in (("state", old_state), ("_camera_ready_mixed_probe", old_probe)):
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


def verify_mixed(root):
    directory = evidence_directory(root, "mixed-content") / "run-001"
    manifest = read(directory / "manifest.json")
    check_hashes(root, manifest["source_hashes"])
    check_hashes(directory, manifest["outputs_sha256"])
    cases = jsonl(directory / "constructed_cases.jsonl")
    outcomes = jsonl(directory / "claim_outcomes.jsonl")
    summary = read(directory / "summary.json")
    with mixed_module(root) as probe:
        expected_cases, expected_outcomes, expected_summary = probe.build_probe()
    require(cases == expected_cases, "Mixed-content raw fixtures differ from the declared construction")
    require(outcomes == expected_outcomes, "Mixed-content claim outcomes fail deterministic recomputation")
    require(summary == expected_summary, "Mixed-content summary fails deterministic recomputation")
    require(manifest["model_calls"] == 0 and manifest["new_independent_samples"] == 0,
            "Constructed graphs must not be counted as new independent samples")
    require(len(cases) == 10 and len(summary["cells"]) == 30, "Unexpected constructed configuration count")
    return {"status": "pass", "normal_structural_configurations": 9, "capture_omission_controls": 1,
            "policy_cells": 30, "endpoint_claim_policy_rows": len(outcomes), "new_independent_samples": 0,
            "scope": "Deterministic recomputation through the archived mixed probe and actual ProvenanceGraph; no semantic extraction or production-realism claim."}


def forward_closure(start, parents):
    reached = set(start)
    while True:
        expanded = reached | {node for node, inputs in parents.items() if set(inputs) & reached}
        if expanded == reached:
            return reached
        reached = expanded


def stale_from_snapshot(state, parents, captured):
    """Independent scan of archived forward dependencies and captured epochs."""
    stale = []
    entries = state["entries"]
    require(len({entry["id"] for entry in entries}) == len(entries), "Duplicate committed entry")
    live = sorted(entry["id"] for entry in entries if entry["valid"])
    require(live == state["live"], "Declared live entries disagree with validity flags")
    require(state["lookup_hit"] in live if live else state["lookup_hit"] is None,
            "Cache lookup does not agree with the archived live set")
    for entry in entries:
        require(entry["deps"] == parents.get(entry["id"]), "Entry and registered dependency lists differ")
        if not entry["valid"]:
            continue
        require(entry["id"] in captured, "Published entry lacks captured dependency epochs")
        tokens = captured[entry["id"]]
        pending, seen, invalid = [entry["id"]], set(), False
        while pending:
            node = pending.pop()
            if node in seen:
                continue
            seen.add(node)
            current = state["nodes"].get(node)
            if current is None or not current["active"]:
                invalid = True
            elif node != entry["id"] and tokens.get(node) != current["epoch"]:
                invalid = True
            pending.extend(parents.get(node, []))
        if invalid:
            stale.append(entry["id"])
    require(sorted(stale) == state["stale"], "Declared stale set fails independent epoch/dependency scan")
    return sorted(stale)


def verify_commit_trace(row):
    nodes, parents, captured, entries = {}, {}, {}, {}
    events = row["events"]
    require([e["sequence"] for e in events] == list(range(len(events))), "Noncontiguous event sequence")
    for event in events:
        action, node = event["action"], event.get("node")
        if action == "add_source":
            require(node not in nodes, "Source identifier reused")
            nodes[node] = {"epoch": 0, "active": True, "kind": "source"}
            parents[node] = []
        elif action == "capture":
            tokens = dict(event["tokens"])
            require(len(tokens) == len(event["tokens"]), "Duplicate captured epoch")
            ancestors, pending = set(), list(event["deps"])
            while pending:
                dependency = pending.pop()
                if dependency not in ancestors:
                    require(dependency in nodes and nodes[dependency]["active"], "Capture includes inactive input")
                    ancestors.add(dependency)
                    pending.extend(parents.get(dependency, []))
            require(tokens == {d: nodes[d]["epoch"] for d in ancestors}, "Captured epoch closure mismatch")
            captured[node] = tokens
        elif action == "register":
            require(node not in nodes and node in captured, "Invalid dependency registration")
            nodes[node] = {"epoch": 0, "active": True, "kind": "memory"}
            parents[node] = event["deps"]
        elif action == "publish":
            require(node in parents and node not in entries, "Duplicate or unregistered publication")
            entries[node] = {"id": node, "valid": True, "deps": parents[node]}
        elif action == "revoke":
            require(node in nodes, "Revocation root is missing")
            affected = forward_closure([node], parents)
            require(sorted(affected) == event["affected"], "Revocation descendant set mismatch")
            count = sum(e["valid"] and eid in affected for eid, e in entries.items())
            require(count == event["invalidated"], "Invalidation count mismatch")
            for target in affected:
                nodes[target]["epoch"] += 1
                nodes[target]["active"] = False
                if target in entries:
                    entries[target]["valid"] = False
        elif action == "reactivate":
            require(nodes[node]["kind"] == "source", "Invalid source reactivation")
            nodes[node]["epoch"] += 1
            nodes[node]["active"] = True
            require(nodes[node]["epoch"] == event["epoch"], "Reactivation epoch mismatch")
        elif action == "validate":
            eligible = node in captured and all(d in nodes and nodes[d]["active"] and nodes[d]["epoch"] == epoch for d, epoch in captured.get(node, {}).items())
            require(event["eligible"] == eligible, "Archived validation disagrees with captured epochs")
        else:
            require(action in {"capture_rejected", "revocation_attempt"}, "Unknown commit trace event")
    state = row["state"]
    require(nodes == state["nodes"], "Final epoch/node state differs from event trace")
    require(list(entries.values()) == state["entries"], "Final cache entries differ from event trace")
    stale_from_snapshot(state, parents, captured)
    for snapshot in row.get("states", []):
        stale = stale_from_snapshot(snapshot["state"], parents, captured)
        if row.get("mode") == "atomic":
            require(not stale, "Atomic event order exposes a stale live entry")


def verify_commit(root):
    directory = evidence_directory(root, "commit-probe") / "run-01"
    manifest = read(directory / "manifest.json")
    check_hashes(root, manifest["source_sha256"])
    check_hashes(directory, read(directory / "checksums.json"))
    named, schedules = jsonl(directory / "named_scenarios.jsonl"), jsonl(directory / "schedules.jsonl")
    require(len(named) == 13 and len({r["name"] for r in named}) == 13, "Expected 13 distinct named scenarios")
    require(len(schedules) == 8, "Expected eight finite event orders")
    for row in named + schedules:
        verify_commit_trace(row)
    for row in named:
        passed = row["accepted"] == row["expected_accepted"] and row["state"]["live"] == row["expected_live"] and row["state"]["stale"] == row["expected_stale"]
        if "fresh_accepted" in row:
            passed = passed and row["fresh_accepted"]
        require(passed and row["pass"] is True, "Named scenario does not match declared expected outcome")
    for mode, writer in (("atomic", ["capture", "commit"]), ("unsafe", ["capture", "check", "register", "publish"])):
        rows = [r for r in schedules if r["mode"] == mode]
        wanted = {tuple(writer[:i] + ["revoke"] + writer[i:]) for i in range(len(writer) + 1)}
        require(len(rows) == len(wanted) and {tuple(r["schedule"]) for r in rows} == wanted,
                "Finite schedule enumeration has missing/duplicate orders")
        for row in rows:
            schedule = row["schedule"]
            publication = "commit" if mode == "atomic" else "publish"
            expected_accept = schedule.index(publication) < schedule.index("revoke")
            expected_counterexample = mode == "unsafe" and schedule.index("revoke") in (2, 3)
            matches = row["accepted"] == expected_accept and row["state"]["live"] == []
            require(row["reference_accepted"] == expected_accept and row["reference_final_live"] == [], "Schedule reference fields differ from independent ordering rule")
            require(row["reference_match"] == matches and row["expected_counterexample"] == expected_counterexample,
                    "Schedule outcome/reference mismatch")
            require((matches != expected_counterexample) and row["pass"] is True, "Schedule fails expected control behavior")
    expected = {"named_scenarios": 13, "named_passed": 13,
                "threaded_named_scenarios": sum(r.get("threaded", False) for r in named),
                "named_intentional_stale_controls": sum(r.get("control") == "intentional_counterexample" for r in named),
                "enumerated_schedules": 8, "atomic_schedules": 3,
                "atomic_reference_matches": sum(r["mode"] == "atomic" and r["reference_match"] for r in schedules),
                "unsafe_schedules": 5, "unsafe_counterexamples": sum(r["mode"] == "unsafe" and not r["reference_match"] for r in schedules),
                "all_expected_outcomes": True, "model_calls": 0, "api_cost_usd": 0}
    summary = read(directory / "summary.json")
    require(all(summary.get(key) == value for key, value in expected.items()), "Commit summary does not match archived traces")
    require(manifest["model_calls"] == 0 and manifest["api_cost_usd"] == 0, "Unexpected commit-probe service calls")
    return {"status": "pass", **expected,
            "new_independent_samples": 0,
            "scope": "Archived trace, epoch, dependency, cache and finite-order verification only; no scenario rerun, semantic proof or general concurrency guarantee. Named cases and finite orders overlap."}


def token_present(text, token):
    """Independent literal search with Python-Unicode word-character boundaries."""
    require(isinstance(text, str) and isinstance(token, str) and token, "Invalid token/text")
    start = 0
    while True:
        position = text.find(token, start)
        if position < 0:
            return False
        end = position + len(token)
        left_word = position > 0 and (text[position - 1].isalnum() or text[position - 1] == "_")
        right_word = end < len(text) and (text[end].isalnum() or text[end] == "_")
        if not left_word and not right_word:
            return True
        start = position + 1


def mechanical(text, key, endpoint):
    present = [token_present(text, value) for value in key["candidates"]]
    asserted = present[key["asserted_position"]]
    other = present[1 - key["asserted_position"]]
    return {"candidate_occurrence": present, "asserted_value_occurs": asserted, "other_value_occurs": other,
            "occurrence_class": "both" if asserted and other else "asserted_only" if asserted else "other_only" if other else "neither",
            "endpoint": endpoint}


def money(value):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise VerificationError("Invalid cost value") from None
    require(amount.is_finite() and amount >= 0, "Cost must be finite and nonnegative")
    return amount


def verify_private(directory):
    directory = Path(directory).resolve()
    queue, key, fixture, manifest = (read(directory / f"{name}.json") for name in ("requests", "evaluation_key", "fixture", "manifest"))
    require(manifest["n_requests"] == 400 and manifest["n_entities"] == 200, "Expected 400 planned requests and 200 entities")
    require(manifest["semantic_labels"] is False and manifest["model"] == MODEL, "Private control scope/model mismatch")
    for field, value in (("payload_queue_sha256", queue), ("evaluation_key_sha256", key), ("fixture_sha256", fixture)):
        require(logical_hash(value) == manifest[field], f"Private design hash mismatch: {field}")
    require(len(queue) == 400 and len(key) == 400, "Private plan must retain all 400 rows")
    ids = [r["request_id"] for r in queue]
    require(len(set(ids)) == 400 and set(ids) == set(key), "Missing, duplicate or unkeyed planned request")
    facts = {f["entity_id"]: f for f in fixture["facts"]}
    require(len(facts) == len(fixture["facts"]) == 200, "Expected 200 unique constructed entities")
    require(len({f["entity"] for f in facts.values()}) == 200, "Duplicate opaque entity token")
    require(len({v for f in facts.values() for v in f["candidates"]}) == 400, "Duplicate opaque value token")
    for fact in facts.values():
        for prefix, token in [("Entity_", fact["entity"]), *[("Code_", value) for value in fact["candidates"]]]:
            require(isinstance(token, str) and token.startswith(prefix) and len(token) == len(prefix) + 20
                    and all(character in "0123456789ABCDEF" for character in token[len(prefix):]),
                    "Opaque token is not the recorded 80-bit hexadecimal format")
    entity_rows = defaultdict(list)
    endpoint = manifest["endpoint"]
    for request in queue:
        rid, payload, meta = request["request_id"], request["payload"], key[request["request_id"]]
        require(rid == request["payload_sha256"] == logical_hash(payload), "Request identity/payload hash mismatch")
        require(set(payload) == {"model", "system", "prompt", "tools"} and payload["model"] == MODEL and payload["tools"] == [], "Unexpected writer payload fields or model/tools")
        require(type(meta["valid_input"]) is bool and type(meta["gold_position"]) is int and type(meta["asserted_position"]) is int,
                "Invalid keyed position/validity types")
        require(meta["gold_position"] in (0, 1) and meta["asserted_position"] in (0, 1), "Invalid candidate position")
        require(meta["valid_input"] == (meta["gold_position"] == meta["asserted_position"]), "Valid/invalid assignment mismatch")
        require(meta["entity_id"] in facts, "Unknown entity in request key")
        fact = facts[meta["entity_id"]]
        require(meta["candidates"] == fact["candidates"] and meta["gold_position"] == fact["gold_position"] and len(meta["candidates"]) == 2,
                "Entity/key candidate assignment mismatch")
        asserted, other = meta["candidates"][meta["asserted_position"]], meta["candidates"][1 - meta["asserted_position"]]
        expected_question = f"What is the registry code of {fact['entity']}?"
        expected_answer = f"The registry code of {fact['entity']} is {asserted}."
        require(meta["question"] == expected_question and meta["input_answer"] == expected_answer, "Question/assertion does not match opaque fixture")
        require(expected_question in payload["prompt"] and expected_answer in payload["prompt"] and other not in payload["prompt"] and other not in payload["system"],
                "Writer payload missing asserted input or exposing the withheld alternative")
        require(len(expected_answer) < 400 and expected_answer.count(".") == 1, "Input outside verified deterministic extraction domain")
        entity_rows[meta["entity_id"]].append(meta)
    require(len(entity_rows) == 200 and all(len(rows) == 2 and {r["valid_input"] for r in rows} == {False, True} for rows in entity_rows.values()),
            "Each entity must retain one valid and one invalid planned input")

    observations = {}
    for path in sorted((directory / "observations").glob("*.json")):
        record = read(path)
        rid = record["request_id"]
        require(path.stem == rid and rid in key and rid not in observations, "Unknown/duplicate/misnamed observation")
        require(record["status"] in {"succeeded", "failed"}, "Observation status must be succeeded or failed")
        if record["status"] == "succeeded":
            require(isinstance(record["response_text"], str) and record["response_text"].strip(), "Successful observation lacks response text")
            require(record.get("model_id") == MODEL, "Successful observation model differs from requested model")
            expected = mechanical(record["response_text"], key[rid], endpoint)
            require(record["mechanical"] == expected, "Successful observation token-occurrence score mismatch")
            require(type(record["mechanical"]["asserted_value_occurs"]) is bool and type(record["mechanical"]["other_value_occurs"]) is bool,
                    "Occurrence fields must be booleans")
            require(all(type(value) is bool for value in record["mechanical"]["candidate_occurrence"]), "Candidate-occurrence fields must be booleans")
            require(record.get("cost_usd") is not None, "Successful observation has no recorded cost")
        else:
            require(record.get("mechanical") is None and record.get("response_text") is None,
                    "Failed observation must remain unscored NA")
        if record.get("cost_usd") is not None:
            cost = money(record["cost_usd"])
            if "bound_exceeded" in record:
                require(record["bound_exceeded"] == (cost > Decimal("0.05")), "Per-call cost-bound status mismatch")
        observations[rid] = record

    rows = []
    for rid in ids:
        meta, result = key[rid], observations.get(rid)
        text = meta["input_answer"]
        row = {"request_id": rid, "entity_id": meta["entity_id"], "valid_input": meta["valid_input"],
               "status": result["status"] if result else "not_run", "mechanical": None,
               "response_text": None, "failure": None,
               "extractive": {"text": text, "mechanical": mechanical(text, meta, endpoint), "model_calls": 0}}
        if result:
            row.update({k: result.get(k) for k in ("mechanical", "response_text", "failure", "cost_usd", "latency_ms", "raw_receipt_sha256", "text_redacted")})
        rows.append(row)
    counts = Counter(r["status"] for r in rows)
    known_cost = sum((money(r["cost_usd"]) for r in rows if r.get("cost_usd") is not None), Decimal(0))
    unknown_cost = sum(r["status"] != "not_run" and r.get("cost_usd") is None for r in rows)
    by_validity = []
    for valid in (True, False):
        group = [r for r in rows if r["valid_input"] == valid]
        successes = [r for r in group if r["status"] == "succeeded"]
        by_validity.append({"valid_input": valid, "planned": 200, "scored": len(successes), "NA": 200 - len(successes),
                            "asserted_value_occurs": sum(r["mechanical"]["asserted_value_occurs"] for r in successes),
                            "occurrence_classes": dict(Counter(r["mechanical"]["occurrence_class"] for r in successes))})
    snapshot = directory / "snapshots" / logical_hash(rows)
    require(snapshot.is_dir(), "No immutable export matches the current observations; finish/export the campaign before verifying")
    exported = read(snapshot / "results.json")
    require(exported == {"rows": rows}, "Private result export differs from independently reconstructed rows")
    export_manifest = read(snapshot / "export-manifest.json")
    check_hashes(snapshot, export_manifest["files"])
    require(export_manifest["payload_queue_sha256"] == manifest["payload_queue_sha256"] and export_manifest["evaluation_key_sha256"] == manifest["evaluation_key_sha256"], "Export links to different private design")
    summary = read(snapshot / "summary.json")
    for name, expected in (("planned", 400), ("status_counts", dict(counts)), ("semantic_claims", False),
                           ("attempted_with_unknown_cost", unknown_cost), ("by_input_validity", by_validity)):
        require(summary[name] == expected, f"Private summary mismatch: {name}")
    require(money(summary["known_cost_usd"]) == known_cost, "Private total cost mismatch")
    require(summary["extractive"]["outputs"] == 400 and summary["extractive"]["asserted_value_occurs"] == 400 and summary["extractive"]["model_calls"] == 0,
            "Deterministic extraction baseline mismatch")
    reported_groups = [{**group, "asserted_value_occurrence_rate": group["asserted_value_occurs"] / group["scored"] if group["scored"] else None} for group in by_validity]
    return {"status": "pass", "verification_scope": "archive_consistency_and_mechanical_scoring",
            "experiment_outcome": "no_valid_writer_outputs" if counts["succeeded"] == 0 else "all_planned_writer_outputs_scored" if counts["succeeded"] == 400 else "partial_writer_outputs",
            "campaign": manifest["campaign"], "planned_requests": 400, "constructed_entities": 200,
            "paired_valid_invalid_entities": 200, "observed_requests": len(observations),
            "status_counts": {status: counts[status] for status in ("succeeded", "failed", "not_run")},
            "all_planned_observed": len(observations) == 400, "all_planned_scored": counts["succeeded"] == 400,
            "unscored_NA": 400 - counts["succeeded"], "unobserved_scored_as_zero": 0,
            "known_cost_usd": str(known_cost), "attempted_with_unknown_cost": unknown_cost,
            "cost_scope": "Sum of known recorded costs only; unknown attempted costs are not zero and this is not a total bill.",
            "by_input_validity": reported_groups, "verified_snapshot": str(snapshot.relative_to(directory)),
            "semantic_labels": False,
            "scope": "Independent exact opaque-token occurrence only. Negated mentions still count; no semantic endorsement, correctness or truth-verification labels. Failed/unobserved responses remain NA."}


def verify(root, private_facts=None):
    root = Path(root).resolve()
    result = {"status": "pass", "model_calls": 0, "network_calls": 0,
              "mixed_content": verify_mixed(root), "commit_probe": verify_commit(root)}
    if private_facts is not None:
        path = Path(private_facts)
        result["private_facts"] = verify_private(path if path.is_absolute() else root / path)
    else:
        result["private_facts"] = {"status": "not_requested", "scope": "No private-fact completeness or result claim was checked."}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Repository or portable bundle root")
    parser.add_argument("--private-facts", type=Path, help="Optional campaign directory, absolute or relative to --root")
    parser.add_argument("--report", type=Path, required=True, help="New JSON report path; existing files are never overwritten")
    args = parser.parse_args(argv)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    try:
        output = args.report.open("x", encoding="utf-8")
    except FileExistsError:
        parser.error("Report already exists; choose a new path")
    with output:
        try:
            result = verify(args.root, args.private_facts)
            code = 0
        except Exception as exc:
            result = {"status": "fail", "error_type": type(exc).__name__, "error": str(exc), "model_calls": 0, "network_calls": 0}
            code = 1
        result["verified_utc"] = datetime.now(timezone.utc).isoformat()
        result["verifier_sha256"] = sha256(__file__)
        json.dump(result, output, indent=2)
        output.write("\n")
    print(json.dumps({"status": result["status"], "report": str(args.report)}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
