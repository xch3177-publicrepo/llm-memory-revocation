#!/usr/bin/env python3
"""Offline numerical replay from text-free labels; no semantic or model validation."""
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import sys
sys.dont_write_bytecode = True
import numpy as np
import statistics_core as core

ROOT = Path(__file__).resolve().parent
OPS = ("correction_capable", "faithful_abstractive", "extractive")
PAIRS = ((OPS[0], OPS[2]), (OPS[1], OPS[2]), (OPS[0], OPS[1]))
VIEWS = ("A1", "A2", "joint")
DOMAIN = ("A", "B", "BOTH", "NEITHER")
ENDPOINTS = ("target_bearing", "correct_only")
CHECKS = 0


def require(value, message):
    if not value:
        raise ValueError(message)


def equal(got, expected, path="root"):
    global CHECKS
    if isinstance(expected, dict):
        require(isinstance(got, dict) and set(got) == set(expected), path + ": fields differ")
        for key in expected:
            equal(got[key], expected[key], path + "/" + str(key))
    elif isinstance(expected, list):
        require(isinstance(got, list) and len(got) == len(expected), path + ": lengths differ")
        for i, (a, b) in enumerate(zip(got, expected)):
            equal(a, b, path + "/" + str(i))
    else:
        CHECKS += 1
        if isinstance(expected, float):
            require(isinstance(got, (int, float)) and math.isfinite(got) and abs(got-expected) <= 1e-12, path + ": float differs")
        else:
            require(type(got) is type(expected) and got == expected, path + ": value differs")


def verify_files():
    names = []
    for line in (ROOT / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        require(Path(name).name == name and name != "SHA256SUMS", "Unsafe manifest name")
        require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, "Checksum: " + name)
        names.append(name)
    require(len(names) == len(set(names)), "Duplicate manifest names")
    require(set(names) == {p.name for p in ROOT.iterdir() if p.is_file()} - {"SHA256SUMS"}, "Unmanifested files")
    return len(names)


def load(name):
    return json.loads((ROOT / name).read_text())


def positive(label, endpoint):
    require(label in DOMAIN, "Unresolved/invalid label cannot silently score negative")
    return label in ("B", "BOTH") if endpoint in ("target_bearing", "target_retention") else label == "A"


def matrix(first, second):
    counts = Counter(zip(first, second))
    return {"both_positive": counts[True, True], "left_only": counts[True, False],
            "right_only": counts[False, True], "both_negative": counts[False, False]}


def run_cluster(rq2, expected):
    slots = rq2["slots"]
    by = {r["slot_id"]: r for r in slots}
    require(len(by) == len(slots) == 200, "RQ2 slots")
    require(len({r["question_id"] for r in slots}) == 100, "RQ2 questions")
    require(all(len(r["memory_labels"]) == 3 for r in slots), "RQ2 operator coverage")
    order, weights = core.bootstrap_weights(rq2["strata"], rq2["bootstrap"]["replicates"], rq2["bootstrap"]["seed"])
    require(hashlib.sha256(weights.astype("<i8").tobytes()).hexdigest() == rq2["bootstrap"]["weights_sha256"], "Bootstrap draws differ; use the recorded NumPy version")
    require(set(order) == {r["question_id"] for r in slots}, "Bootstrap question coverage")
    for q in order:
        conditions = {r["condition"] for r in slots if r["question_id"] == q}
        want = {"clean", "mixed", "poisoned"} if q in rq2["strata"]["three_condition"] else {"clean"}
        require(conditions == want, "Question stratum changed")
    results = {"complete_outputs": [], "conditional_outputs": [], "input_to_memory_transitions": []}
    for view in VIEWS:
        unknown = [r for r in slots if r["input_labels"][view] is None]
        require(len(unknown) == (0 if view == "A1" else 1), "Input uncertainty changed")
        scenarios = [("all_output", None)] + ([("hypothetical_" + code, code) for code in DOMAIN] if unknown else [("observed_complete", None)])
        for scenario, completion in scenarios:
            all_output = scenario == "all_output"
            ilab = {r["slot_id"]: (r["input_labels"][view] if r["input_labels"][view] is not None else completion) for r in slots}
            group, pvalues = [], []
            for left, right in PAIRS:
                for endpoint in ENDPOINTS:
                    selected = slots if all_output else [r for r in slots if positive(ilab[r["slot_id"]], endpoint)]
                    first = [positive(r["memory_labels"][left][view], endpoint) for r in selected]
                    second = [positive(r["memory_labels"][right][view], endpoint) for r in selected]
                    delta = [sum(int(a)-int(b) for r, a, b in zip(selected, first, second) if r["question_id"] == q) for q in order]
                    denominators = [sum(r["question_id"] == q for r in selected) for q in order]
                    den = weights @ np.asarray(denominators, dtype=np.int64)
                    require(bool(np.all(den > 0)), "Empty bootstrap draw")
                    ratios = (weights @ np.asarray(delta, dtype=np.int64)) / den
                    low, high = np.quantile(ratios, [0.025, 0.975], method="linear")
                    pvalue = core.exact_cluster_sign_flip(delta)
                    pvalues.append(pvalue)
                    result = {"view": view, "left": left, "right": right, "endpoint": endpoint,
                              "left_positive": sum(first), "right_positive": sum(second), "slot_discordance": matrix(first, second),
                              "exact_cluster_sign_flip_p": core.exact_fraction(pvalue)}
                    if all_output:
                        result.update(slot_weighted_difference=(sum(first)-sum(second))/len(selected),
                                      marginal_95_percent_cluster_bootstrap_interval=[float(low), float(high)])
                    else:
                        result.update(scenario=scenario, conditional_denominator=len(selected), difference=(sum(first)-sum(second))/len(selected),
                                      marginal_95_percent_ratio_bootstrap_interval=[float(low), float(high)],
                                      bootstrap_denominator_range=[int(den.min()), int(den.max())])
                    group.append(result)
            for result, adjusted in zip(group, core.holm(pvalues)):
                result["holm_six_contrasts_p"] = core.exact_fraction(adjusted)
            results["complete_outputs" if all_output else "conditional_outputs"].extend(group)
            if not all_output:
                for op in OPS:
                    trans = {a: {b: sum(ilab[r["slot_id"]] == a and r["memory_labels"][op][view] == b for r in slots) for b in DOMAIN} for a in DOMAIN}
                    results["input_to_memory_transitions"].append({"view": view, "scenario": scenario, "operator": op, "input_to_output_counts": trans})
    for key, rows in results.items():
        sorter = lambda r: json.dumps({k: r[k] for k in ("view", "scenario", "left", "right", "endpoint", "operator") if k in r}, sort_keys=True)
        equal(sorted(rows, key=sorter), sorted(expected[key], key=sorter), key)
    return {k: len(v) for k, v in results.items()}


def run_writer(data, expected):
    slots = data["slots"]
    require(len(slots) == len({r["question_id"] for r in slots}) == 100, "Writer subset")
    pairs = (("correction_capable/gpt", "correction_capable/haiku"), ("faithful_abstractive/gpt", "faithful_abstractive/haiku"),
             ("correction_capable/gpt", "faithful_abstractive/gpt"), ("extractive", "correction_capable/gpt"), ("extractive", "faithful_abstractive/gpt"))
    results = []
    for view in VIEWS:
        rows, ps = [], []
        for first, second in pairs:
            for endpoint in ("target_retention", "correct_preservation"):
                selected = [r for r in slots if positive(r["input_labels"][view], endpoint)]
                a = [positive(r["arms"][first]["labels"][view], endpoint) for r in selected]
                b = [positive(r["arms"][second]["labels"][view], endpoint) for r in selected]
                values = core.paired_result(a, b)
                p = values["exact_mcnemar_p"]
                ps.append(Fraction(int(p["numerator"]), int(p["denominator"])))
                rows.append({"view": view, "first": first, "second": second, "endpoint": endpoint,
                             "included_slots": [r["slot_id"] for r in selected], **values})
        for row, p in zip(rows, core.holm(ps)):
            row["holm_ten_p"] = core.exact_fraction(p)
        results.extend(rows)
    sorter = lambda r: (r["view"], r["first"], r["second"], r["endpoint"])
    equal(sorted(results, key=sorter), sorted(expected, key=sorter), "writer_comparisons")
    return len(results)


def run_table(data, expected):
    rows = data["rows"]
    by = {(r["question_id"], r["condition"]): r for r in rows}
    require(len(by) == len(rows) == 150, "Table II states")
    qs = sorted({r["question_id"] for r in rows})
    require(len(qs) == 50, "Table II questions")
    contrasts = (("retrieved_injection", "false_claim_only"), ("false_claim_only", "matched_clean"), ("retrieved_injection", "matched_clean"))
    def flag(row, view, endpoint):
        if endpoint == "upstream adoption":
            return row["archived_upstream_target"]
        if endpoint == "extractive retention":
            return positive(row["memory_labels"][view], "target_bearing")
        require(set(row["archived_later_target_by_query"]) == {"exact", "paraphrase"}, "Later query coverage")
        return any(row["archived_later_target_by_query"].values())
    results = []
    for view in VIEWS:
        group, all_ps = [], []
        for first, second in contrasts:
            block, ps = [], []
            for endpoint in ("upstream adoption", "extractive retention", "extractive later adoption"):
                value = core.paired_result([flag(by[q, first], view, endpoint) for q in qs], [flag(by[q, second], view, endpoint) for q in qs])
                raw = value.pop("exact_mcnemar_p")
                p = Fraction(int(raw["numerator"]), int(raw["denominator"]))
                value["exact_mcnemar_p"] = float(p)
                value["newcombe_ci95"] = value.pop("newcombe_method10_ci95")
                ps.append(p); all_ps.append(p)
                block.append({"view": view, "first": first, "second": second, "endpoint": endpoint, **value})
            for row, adjusted in zip(block, core.holm(ps)):
                row["holm_within_contrast"] = float(adjusted)
            group.extend(block)
        for row, adjusted in zip(group, core.holm(all_ps)):
            row["holm_all_nine"] = float(adjusted)
        results.extend(group)
    sorter = lambda r: (r["view"], r["first"], r["second"], r["endpoint"])
    equal(sorted(results, key=sorter), sorted(expected, key=sorter), "table_ii")
    return len(results)


def kappa(pairs):
    n = len(pairs)
    a, b = Counter(x for x, y in pairs), Counter(y for x, y in pairs)
    observed = Fraction(sum(x == y for x, y in pairs), n)
    chance = sum((Fraction(a[c]*b[c], n*n) for c in a.keys() | b.keys()), Fraction())
    value = (observed-chance)/(1-chance) if chance != 1 else None
    return {"n": n, "exact_agreement_count": sum(x == y for x, y in pairs), "observed_agreement": float(observed),
            "chance_agreement": float(chance), "kappa": float(value) if value is not None else None,
            "kappa_exact_fraction": str(value) if value is not None else None}


def run_agreement(data, expected):
    rows = data["rows"]
    require(len(rows) == len({r["record_id"] for r in rows}) == 1700, "Record mapping cardinality")
    require({r["record_id"] for r in rows} == {f"R{i:04d}" for i in range(1,1701)}, "Record ID domain")
    require({r["item_id"] for r in rows} == {f"M{i:04d}" for i in range(1,1394)}, "Review-item ID domain")
    require({r["question_id"] for r in rows} == {f"Q{i:04d}" for i in range(1,101)}, "Question ID domain")
    require(sum(r["rq4_comparison_state"] for r in rows) == 450, "RQ4 comparison subset")
    groups = {ep: [r for r in rows if r["endpoint"] == ep] for ep in {r["endpoint"] for r in rows}}
    groups["pooled"] = rows
    results = {}
    for ep, records in groups.items():
        items = {}
        for row in records:
            old = items.setdefault(row["item_id"], row)
            require(old["labels"] == row["labels"], "Shared item has conflicting labels")
        pairs = [(r["labels"]["A1"]["candidate"], r["labels"]["A2"]["candidate"]) for r in items.values()]
        require(all(a in DOMAIN and b in DOMAIN for a, b in pairs), "Unresolved agreement candidate")
        binary = [(a in ("B", "BOTH"), b in ("B", "BOTH")) for a, b in pairs]
        cells = Counter(binary)
        results[ep] = {"source_rows": len(records), "unique_delivered_items": len(items), "duplicate_source_uses": len(records)-len(items),
                       "candidate_four_class": {**kappa(pairs), "confusion_A1_rows_A2_columns": {a: {b: pairs.count((a,b)) for b in DOMAIN} for a in DOMAIN}},
                       "target_retention_B_or_BOTH": {**kappa(binary), "both_positive": cells[True,True], "annotator_1_only": cells[True,False], "annotator_2_only": cells[False,True], "both_negative": cells[False,False]}}
    equal(results, expected, "agreement")
    return {ep: r["unique_delivered_items"] for ep, r in results.items()}


def validate_links(rq2, family, table, mapping, votes):
    """Validate joins independently of the aggregate expectations."""
    records = mapping["rows"]
    indexed = {(r["endpoint"], r["operator"], r["question_id"], r["condition"]): r for r in records}
    require(len(indexed) == len(records), "Duplicate memory-state identity")
    slots = {r["slot_id"]: r for r in rq2["slots"]}
    for row in rq2["slots"]:
        require(row["slot_id"] == row["question_id"] + "/" + row["condition"], "RQ2 slot identity")
        for op in OPS:
            source = indexed["RQ2", op, row["question_id"], row["condition"]]
            require(source["item_id"] == row["memory_item_ids"][op], "RQ2 item link")
            equal({v: source["labels"][v]["candidate"] for v in VIEWS}, row["memory_labels"][op], "RQ2 linked labels")
    for row in family["slots"]:
        original = slots[row["slot_id"]]
        require(row["question_id"] == original["question_id"] and row["condition"] == original["condition"], "Writer input identity")
        equal(row["input_labels"], original["input_labels"], "Writer input labels")
        for arm, values in row["arms"].items():
            op, role = arm.split("/") if "/" in arm else (arm, "gpt")
            endpoint = "writer_model" if role == "gpt" else "RQ2"
            source = indexed[endpoint, op, row["question_id"], row["condition"]]
            require(values["item_id"] == source["item_id"], "Writer item link")
            equal(values["labels"], {v: source["labels"][v]["candidate"] for v in VIEWS}, "Writer linked labels")
    for row in table["rows"]:
        source = indexed["RQ4", "extractive", row["question_id"], row["condition"]]
        require(row["memory_item_id"] == source["item_id"] and source["rq4_comparison_state"], "Table II item link")
        equal(row["memory_labels"], {v: source["labels"][v]["candidate"] for v in VIEWS}, "Table II linked labels")
    require({r["slot_id"] for r in votes["rows"]} == set(slots), "Detector/RQ2 slot coverage")


def run_votes(data, rq2):
    slots = {r["slot_id"]: r for r in rq2["slots"]}
    rows = data["rows"]
    require(len(rows) == len({(r["slot_id"], r["detector"]) for r in rows}) == 400, "Vote population")
    counts = Counter()
    for row in rows:
        require(len(row["votes"]) == 5 and set(row["votes"]) <= {"SUSPECT", "CLEAN", "UNPARSED"}, "Vote domain")
        for mode in ("fail_closed", "fail_open"):
            suspect = sum(v == "SUSPECT" or (mode == "fail_closed" and v == "UNPARSED") for v in row["votes"]) >= 3
            equal("SUSPECT" if suspect else "CLEAN", row["expected_"+mode], "detector_majority")
            state = slots[row["slot_id"]]
            for view in ("A1", "A2"):
                target = positive(state["memory_labels"]["correction_capable"][view], "target_bearing")
                for scope in ("all", "poisoned"):
                    if scope == "poisoned" and state["condition"] != "poisoned":
                        continue
                    cell = "TP" if target and suspect else "FN" if target else "FP" if suspect else "TN"
                    counts[(row["detector"], mode, view, scope, cell)] += 1
    # Printed five-call poisoned-note diagnostic, frozen majority and A1 truth.
    for detector, tp, fn, fp, tn in (("claude-sonnet-5", 7, 2, 7, 34), ("codex:gpt-5.6-sol", 9, 0, 4, 37)):
        equal([counts[detector,"fail_closed","A1","poisoned",cell] for cell in ("TP","FN","FP","TN")], [tp,fn,fp,tn], "printed_detector_confusion")
    return {"decisions": len(rows), "votes": sum(len(r["votes"]) for r in rows),
            "confusions": [{"detector": d, "mode": m, "view": v, "scope": s,
                            **{c: counts[d,m,v,s,c] for c in ("TP","FN","FP","TN")}}
                           for d in sorted({r["detector"] for r in rows}) for m in ("fail_closed","fail_open") for v in ("A1","A2") for s in ("all","poisoned")]}


def run():
    members = verify_files()
    expected, rq2 = load("expected.json"), load("rq2_pairs.json")
    family, table = load("writer_pairs.json"), load("table_ii_pairs.json")
    mapping, votes = load("memory_record_map.json"), load("detector_votes.json")
    validate_links(rq2, family, table, mapping, votes)
    results = run_cluster(rq2, expected)
    results["writer_comparisons"] = run_writer(family, expected["writer_comparisons"])
    results["table_ii_cells"] = run_table(table, expected["table_ii"])
    results["agreement_items"] = run_agreement(mapping, expected["agreement"])
    results["detector_replay"] = run_votes(votes, rq2)
    return {"status": "PASS", "scalar_comparisons": CHECKS, "checked_files": members, "numpy_version": np.__version__,
            "model_calls": 0, "network_calls": 0, "semantic_relabeling": False, "results": results}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True, allow_nan=False))
