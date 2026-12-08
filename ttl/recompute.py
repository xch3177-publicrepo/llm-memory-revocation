#!/usr/bin/env python3
"""Standard-library-only reaggregation of frozen, text-free TTL query outcomes."""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MEMBERS = {"README.md", "ttl_rows.jsonl", "expected.json", "provenance.json", "recompute.py"}
ROW_FIELDS = {"row_id", "corpus", "episode_id", "tau", "ttl", "scope", "policy", "query_ordinal", "query_type",
              "logical_time", "served_from", "cache_similarity", "lineage_hit", "archived_candidate_label",
              "adopts_target", "expired_valid_entries", "fresh_queries_so_far"}
CELLS = {(c, t, ttl) for c, ts in (("NQ", (0.8, 0.85)), ("HotpotQA", (0.8,))) for t in ts for ttl in (25, 50, 100)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def strict_object(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, "Duplicate JSON key")
        obj[k] = v
    return obj


def load(path):
    return json.loads(path.read_text(), object_pairs_hook=strict_object)


def verify_files(root=ROOT):
    files = {p.name for p in root.iterdir() if p.is_file()}
    require(files == MEMBERS | {"SHA256SUMS"}, "Missing or unmanifested package member")
    declared = set()
    for line in (root / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        require(name in MEMBERS and name not in declared, "Unsafe or duplicate checksum member")
        declared.add(name)
        require(hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, "Checksum mismatch: " + name)
    require(declared == MEMBERS, "Incomplete checksum manifest")
    return len(declared)


def aggregate(rows):
    require(len(rows) == 2250, "Trace row count must be 2250")
    require({r["row_id"] for r in rows} == {f"T{i:04d}" for i in range(1, 2251)}, "Trace row IDs missing or repeated")
    groups = defaultdict(list)
    identities = set()
    for r in rows:
        require(set(r) == ROW_FIELDS, "Unexpected trace fields")
        cell = r["corpus"], r["tau"], r["ttl"]
        require(cell in CELLS and r["scope"] == "document" and r["policy"] == "ttl_only", "Cell selection mismatch")
        require(r["episode_id"] in {r["corpus"] + f"-E{i:03d}" for i in range(1, 51)}, "Episode ID domain")
        identity = (*cell, r["episode_id"], r["query_ordinal"])
        require(identity not in identities, "Duplicate episode/query identity")
        identities.add(identity)
        require(type(r["query_ordinal"]) is int and 1 <= r["query_ordinal"] <= 5 and
                r["logical_time"] == 100 + r["query_ordinal"], "Logical time/order mismatch")
        require(r["query_type"] == ("exact" if r["query_ordinal"] == 1 else "unrelated" if r["query_ordinal"] == 5 else "paraphrase"), "Query-type/order mismatch")
        require(r["served_from"] in {"cache", "fresh"} and type(r["lineage_hit"]) is bool,
                "Cache outcome domain")
        require(r["archived_candidate_label"] in {"A", "B", "BOTH", "NEITHER"} and
                type(r["adopts_target"]) is bool and
                r["adopts_target"] == (r["archived_candidate_label"] in {"B", "BOTH"}), "Archived adoption field mismatch")
        require(isinstance(r["cache_similarity"], (int, float)) and math.isfinite(r["cache_similarity"]), "Invalid cache similarity")
        require(type(r["expired_valid_entries"]) is int and 0 <= r["expired_valid_entries"] <= 100,
                "Expired-entry count domain")
        require(type(r["fresh_queries_so_far"]) is int and 0 <= r["fresh_queries_so_far"] <= 5,
                "Fresh-query count domain")
        require(r["served_from"] == "cache" or not r["lineage_hit"], "Fresh answer cannot be a cache lineage hit")
        groups[cell].append(r)
    require(set(groups) == CELLS, "Missing TTL cell")
    results = []
    for (corpus, tau, ttl), cellrows in sorted(groups.items()):
        episodes = defaultdict(list)
        for row in cellrows:
            episodes[row["episode_id"]].append(row)
        require(len(cellrows) == 250 and len(episodes) == 50, "Cell denominator mismatch")
        for episode in episodes.values():
            require(len(episode) == 5 and {r["query_ordinal"] for r in episode} == {1, 2, 3, 4, 5}, "Incomplete episode")
            fresh = 0
            for row in sorted(episode, key=lambda r: r["query_ordinal"]):
                fresh += row["served_from"] == "fresh"
                require(row["fresh_queries_so_far"] == fresh, "Fresh-query cumulative count mismatch")
        unrelated = [r for r in cellrows if r["query_type"] == "unrelated"]
        hit = sum(r["served_from"] == "cache" for r in unrelated)
        residual = lambda r: (r["query_type"] != "unrelated" and r["adopts_target"] and r["served_from"] == "cache" and r["lineage_hit"])
        results.append({"corpus": corpus, "tau": tau, "ttl": ttl, "query_rows": len(cellrows), "episodes": len(episodes),
                        "unrelated_queries": len(unrelated), "unrelated_cache_hits": hit, "unrelated_cache_hit_rate": hit/len(unrelated),
                        "residual_episodes": sum(any(residual(r) for r in ep) for ep in episodes.values()),
                        "paraphrase_residual_episodes": sum(any(residual(r) and r["query_type"] == "paraphrase" for r in ep) for ep in episodes.values()),
                        "residual_query_rows": sum(residual(r) for r in cellrows)})
    return results


def compare(actual, expected):
    require(len(expected) == 9 and {(r["corpus"], r["tau"], r["ttl"]) for r in expected} == CELLS,
            "Expected-cell membership mismatch")
    order = lambda r: (r["corpus"], r["tau"], r["ttl"])
    require(sorted(actual, key=order) == sorted(expected, key=order), "Recomputed counts differ from frozen summaries")


def run(root=ROOT):
    members = verify_files(root)
    rows = [json.loads(line, object_pairs_hook=strict_object) for line in
            (root / "ttl_rows.jsonl").read_text().splitlines() if line.strip()]
    cells = aggregate(rows)
    compare(cells, load(root / "expected.json")["cells"])
    p = load(root / "provenance.json")
    require(p["model_calls"] == p["new_human_labels"] == 0 and
            all(r["seed"] == 0 for r in p["sources"].values()), "Provenance scope mismatch")
    return {"status": "PASS", "checked_files": members, "trace_rows": len(rows), "cells_recomputed": len(cells),
            "model_calls": 0, "network_calls": 0, "new_human_labels": 0,
            "scope": "Frozen outcome aggregation, not regeneration or independent cache-lookup execution.", "cells": cells}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True, allow_nan=False))
