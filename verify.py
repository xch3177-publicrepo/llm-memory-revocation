#!/usr/bin/env python3
"""Offline structural checks for this aggregate package; no external dependencies."""
import csv
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
lines = (root / "SHA256SUMS").read_text().splitlines()
names = []
for line in lines:
    digest, name = line.split("  ", 1)
    assert Path(name).name == name, "unsafe manifest name"
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name
    names.append(name)
assert len(names) == len(set(names))
assert set(names) == {p.name for p in root.iterdir() if p.is_file()} - {"SHA256SUMS"}
figure = json.loads((root / "figure_operators_values.json").read_text())
assert len(figure) == 24
keys = [(r["view"], r["operator"], r["endpoint"], r["detector"]) for r in figure]
assert len(keys) == len(set(keys))
for row in figure:
    assert 0 <= row["lower_count"] <= row["upper_count"] <= row["fixed_n"]
    assert 0 <= row["descriptive_wilson_lower"] <= row["descriptive_wilson_upper"] <= 1
policies = list(csv.DictReader((root / "figure_policies_values.csv").open()))
assert len(policies) == 16
for row in policies:
    for field in ("demand_asserts_correct", "demand_adopts_target", "demand_attributable_adoption"):
        assert 0 <= int(row[field]) <= int(row[field + "_upper"]) <= int(row["demand_served"]) <= 300
    regen = row["policy"] == "lineage_guided_regeneration"
    assert (row["answer_label_source"] == "archived_missing_regenerated_answer_text") == regen
    assert (row["answer_unknown_n"] == "") == regen
human = json.loads((root / "human_later_summary.json").read_text())
assert len(human["rq2"]) == 27 and len(human["rq3_nonregeneration"]) == 33
for row in human["rq2"] + human["rq3_nonregeneration"]:
    a = row["human_answers"]
    assert a["known_n"] + a["unknown_n"] == a["served_n"]
    assert a["served_n"] + a["unavailable_n"] == a["fixed_n"]
    assert sum(a["candidate_counts"].values()) == a["known_n"]
    for field in ("target_bearing", "correct_only"):
        assert a[field]["upper_count"] - a[field]["lower_count"] == a["unknown_n"]
    if row["view"] == "joint":
        assert a["unknown_n"] == 0
for row in figure:
    if row["endpoint"] != "later_adoption_given_retention":
        continue
    a = next(r["human_answers"] for r in human["rq2"] if (r["view"], r["operator"], r["memory_group"]) == (row["view"], row["operator"], "retaining"))
    assert row["fixed_n"] == a["fixed_n"]
    assert row["lower_count"] == a["target_bearing"]["lower_count"]
    assert row["upper_count"] == a["target_bearing"]["upper_count"]
stats = json.loads((root / "full_output_comparisons.json").read_text())
assert len(stats["comparisons"]) == 18
for c in stats["comparisons"]:
    assert c["left_positive"] - c["right_positive"] == c["left_minus_right_count"]
    assert sum(c["slot_discordance"].values()) == c["paired_slots"] == 200
    for field in ("exact_cluster_sign_flip_p", "holm_six_contrasts_p"):
        p = c[field]
        assert abs(int(p["numerator"]) / int(p["denominator"]) - p["value"]) < 1e-14
print("PASS: checksums, 24 figure points, 16 policy rows, 60 human aggregate rows and 18 frozen comparisons")
