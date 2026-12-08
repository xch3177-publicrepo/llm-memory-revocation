"""Zero-model, single-process commit/revocation mechanism probe.

This additive wrapper reuses state.ProvenanceGraph and state.SemanticCache.
It is not the historical experiment implementation or a distributed protocol.
The intentionally unsafe methods are counterexample controls, not APIs to deploy.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import threading
from typing import Callable

import numpy as np

from state import CacheEntry, ProvenanceGraph, SemanticCache

ROOT = Path(__file__).resolve().parents[1]
WAIT_SECONDS = 5


@dataclass(frozen=True)
class Candidate:
    node_id: str
    deps: tuple[str, ...]
    tokens: tuple[tuple[str, int], ...]


class EpochStore:
    """All public state access shares one lock; node IDs are never reused.

    Tokens cover recorded ancestors, including intermediate derived memories.
    Source reactivation advances its epoch and never revives old derived state.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.trace_lock = threading.Lock()
        self.graph = ProvenanceGraph()
        self.cache = SemanticCache()
        self.nodes: dict[str, dict] = {}
        self.committed: dict[str, Candidate] = {}
        self.events: list[dict] = []

    def event(self, action: str, **details):
        with self.trace_lock:
            self.events.append({"sequence": len(self.events), "thread": threading.current_thread().name,
                                "action": action, **details})

    def add_source(self, node_id: str):
        with self.lock:
            if node_id in self.nodes:
                raise ValueError("node IDs cannot be reused")
            self.nodes[node_id] = {"epoch": 0, "active": True, "kind": "source"}
            self.graph.add(node_id, "source", [])
            self.event("add_source", node=node_id)

    def capture(self, node_id: str, deps: list[str]) -> Candidate | None:
        with self.lock:
            if node_id in self.nodes or not deps:
                raise ValueError("fresh candidate ID and nonempty dependencies required")
            closure, pending = set(), list(deps)
            while pending:
                dep = pending.pop()
                if dep in closure:
                    continue
                if dep not in self.nodes or not self.nodes[dep]["active"]:
                    self.event("capture_rejected", node=node_id, dependency=dep)
                    return None
                closure.add(dep)
                pending.extend(self.graph.deps.get(dep, []))
            candidate = Candidate(node_id, tuple(deps),
                                  tuple((dep, self.nodes[dep]["epoch"]) for dep in sorted(closure)))
            self.event("capture", node=node_id, deps=list(candidate.deps), tokens=list(candidate.tokens))
            return candidate

    def _eligible(self, candidate: Candidate) -> bool:
        return all(dep in self.nodes and self.nodes[dep]["active"] and
                   self.nodes[dep]["epoch"] == epoch for dep, epoch in candidate.tokens)

    def _register(self, candidate: Candidate):
        if candidate.node_id in self.nodes:
            raise ValueError("node IDs cannot be reused")
        self.graph.add(candidate.node_id, "memory", list(candidate.deps))
        self.nodes[candidate.node_id] = {"epoch": 0, "active": True, "kind": "memory"}
        self.event("register", node=candidate.node_id, deps=list(candidate.deps))

    def _publish(self, candidate: Candidate):
        self.cache.write(CacheEntry(candidate.node_id, "synthetic query", np.array([1.0]),
                                    "synthetic fixed payload; no model call", list(candidate.deps),
                                    "probe"))
        self.committed[candidate.node_id] = candidate
        self.event("publish", node=candidate.node_id)

    def commit(self, candidate: Candidate | None, after_check: Callable | None = None,
               after_register: Callable | None = None) -> bool:
        if candidate is None:
            return False
        with self.lock:
            ok = self._eligible(candidate)
            self.event("validate", node=candidate.node_id, eligible=ok, atomic=True)
            if not ok:
                return False
            if after_check:
                after_check()
            self._register(candidate)
            if after_register:
                after_register()
            self._publish(candidate)
            return True

    def unsafe_check(self, candidate: Candidate | None) -> bool:
        with self.lock:
            ok = candidate is not None and self._eligible(candidate)
            self.event("validate", node=candidate.node_id if candidate else None, eligible=ok, atomic=False)
            return ok

    def unsafe_register(self, candidate: Candidate):
        with self.lock:
            self._register(candidate)

    def unsafe_publish(self, candidate: Candidate):
        with self.lock:
            self._publish(candidate)

    def revoke(self, node_id: str):
        with self.lock:
            if node_id not in self.nodes:
                raise KeyError(node_id)
            affected = {node_id} | self.graph.descendants([node_id])
            for node in affected:
                self.nodes[node]["epoch"] += 1
                self.nodes[node]["active"] = False
            invalidated = self.cache.invalidate(affected, "epoch_probe_revocation")
            self.event("revoke", node=node_id, affected=sorted(affected), invalidated=invalidated)
            return affected

    def reactivate_source(self, node_id: str):
        with self.lock:
            if self.nodes[node_id]["kind"] != "source":
                raise ValueError("only source reactivation is supported")
            self.nodes[node_id]["epoch"] += 1
            self.nodes[node_id]["active"] = True
            self.event("reactivate", node=node_id, epoch=self.nodes[node_id]["epoch"])

    def snapshot(self) -> dict:
        with self.lock:
            hit, _ = self.cache.lookup(np.array([1.0]), 0.5)
            return {"nodes": {k: dict(v) for k, v in sorted(self.nodes.items())},
                    "entries": [{"id": e.entry_id, "valid": e.valid, "deps": e.deps}
                                for e in self.cache.entries],
                    "live": sorted(e.entry_id for e in self.cache.entries if e.valid),
                    "lookup_hit": hit.entry_id if hit else None,
                    "stale": reference_stale_entries(self)}


def reference_stale_entries(store: EpochStore) -> list[str]:
    """Independent oracle: scan each published entry's input edges backwards.

    Never uses graph.children, graph.descendants, or EpochStore._eligible.
    Also compares captured epochs: active status alone cannot detect ABA.
    Caller holds the store lock, or has finished all workers.
    """
    stale = []
    for entry in store.cache.entries:
        if not entry.valid:
            continue
        observed = dict(store.committed[entry.entry_id].tokens)
        pending, seen, invalid = [entry.entry_id], set(), False
        while pending:
            node = pending.pop()
            if node in seen:
                continue
            seen.add(node)
            state = store.nodes.get(node)
            if state is None or not state["active"]:
                invalid = True
            elif node != entry.entry_id and observed.get(node) != state["epoch"]:
                invalid = True
            pending.extend(store.graph.deps.get(node, []))
        if invalid:
            stale.append(entry.entry_id)
    return sorted(stale)


def wait(event: threading.Event):
    if not event.wait(WAIT_SECONDS):
        raise TimeoutError("controlled schedule event was not reached")


def workers(writer: Callable, revoker: Callable):
    failures = []

    def guarded(fn):
        try:
            fn()
        except BaseException as exc:
            failures.append(exc)

    threads = [threading.Thread(target=guarded, args=(fn,), name=name, daemon=True)
               for fn, name in [(writer, "writer"), (revoker, "revoker")]]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(WAIT_SECONDS * 2)
    if any(thread.is_alive() for thread in threads):
        raise TimeoutError("controlled schedule did not finish")
    if failures:
        raise failures[0]


def new_store():
    store = EpochStore()
    for node in ["source:a", "source:b", "source:independent"]:
        store.add_source(node)
    return store


def row(name: str, store: EpochStore, accepted: bool, expected_accepted: bool,
        expected_live: list[str], expected_stale: list[str], **extra) -> dict:
    state = store.snapshot()
    return {"name": name, "accepted": accepted, "expected_accepted": expected_accepted,
            "expected_live": expected_live, "expected_stale": expected_stale,
            "pass": accepted == expected_accepted and state["live"] == expected_live
                    and state["stale"] == expected_stale,
            "state": state, "events": store.events, **extra}


def named_scenarios() -> list[dict]:
    rows = []
    for gap in ["retrieval", "unsafe_check", "unsafe_registration", "atomic_check", "atomic_registration"]:
        store = new_store()
        candidate = store.capture("memory:pending", ["source:a"])
        ready, revoked, attempting = threading.Event(), threading.Event(), threading.Event()
        outcome = {}

        def checkpoint():
            ready.set()
            wait(attempting if gap.startswith("atomic") else revoked)

        def writer():
            if gap == "retrieval":
                checkpoint()
                outcome["accepted"] = store.commit(candidate)
            elif gap.startswith("atomic"):
                hooks = {"after_check" if gap == "atomic_check" else "after_register": checkpoint}
                outcome["accepted"] = store.commit(candidate, **hooks)
            else:
                outcome["accepted"] = store.unsafe_check(candidate)
                if gap == "unsafe_check":
                    checkpoint()
                store.unsafe_register(candidate)
                if gap == "unsafe_registration":
                    checkpoint()
                store.unsafe_publish(candidate)

        def revoker():
            wait(ready)
            store.event("revocation_attempt", node="source:a")
            attempting.set()
            store.revoke("source:a")
            revoked.set()

        workers(writer, revoker)
        unsafe = gap.startswith("unsafe")
        rows.append(row(gap, store, outcome["accepted"], gap != "retrieval",
                        ["memory:pending"] if unsafe else [], ["memory:pending"] if unsafe else [],
                        threaded=True, control="intentional_counterexample" if unsafe else "atomic_protocol"))

    store = new_store()
    first = store.capture("memory:first", ["source:a"])
    assert store.commit(first)
    assert store.commit(store.capture("memory:second", ["memory:first", "source:b"]))
    affected = store.revoke("source:a")
    rows.append(row("commit_then_revoke_chain", store, True, True, [], [],
                    affected=sorted(affected), threaded=False))

    store = new_store()
    old = store.capture("memory:old", ["source:a"])
    store.revoke("source:a")
    store.reactivate_source("source:a")
    accepted = store.commit(old)
    fresh_accepted = store.commit(store.capture("memory:fresh", ["source:a"]))
    rows.append(row("aba_old_rejected_fresh_accepted", store, accepted, False, ["memory:fresh"], [],
                    fresh_accepted=fresh_accepted, threaded=False))
    rows[-1]["pass"] &= fresh_accepted

    for revoked in ["source:a", "source:b", "source:independent"]:
        store = new_store()
        candidate = store.capture("memory:multi", ["source:a", "source:b"])
        store.revoke(revoked)
        expected = revoked == "source:independent"
        rows.append(row("multi_dependency_" + revoked.replace(":", "_"), store,
                        store.commit(candidate), expected, ["memory:multi"] if expected else [], [],
                        threaded=False))

    for revoked in ["memory:middle", "source:a"]:
        store = new_store()
        assert store.commit(store.capture("memory:middle", ["source:a"]))
        candidate = store.capture("memory:pending", ["memory:middle", "source:b"])
        store.revoke(revoked)
        rows.append(row("derived_dependency_" + revoked.replace(":", "_"), store,
                        store.commit(candidate), False, [], [], threaded=False))

    store = new_store()
    rows.append(row("clean_no_revocation", store, store.commit(store.capture("memory:clean", ["source:a"])),
                    True, ["memory:clean"], [], threaded=False))
    return rows


def enumerated_schedules() -> list[dict]:
    """All placements of one atomic revoke among one ordered writer's events.

    Safe events: capture, atomic commit (3 placements).
    Unsafe events: capture, check, register, publish (5 placements).
    Reference allows publication iff its captured input is still eligible at
    publication. Since every schedule revokes source:a once, final live=[] always.
    These eight schedules are finite model exploration, not random samples.
    """
    results = []
    for mode, writer in [("atomic", ["capture", "commit"]),
                         ("unsafe", ["capture", "check", "register", "publish"])]:
        for position in range(len(writer) + 1):
            schedule = writer[:position] + ["revoke"] + writer[position:]
            store, candidate, checked, accepted = new_store(), None, False, False
            steps = []
            for action in schedule:
                if action == "capture":
                    candidate = store.capture("memory:pending", ["source:a"])
                elif action == "revoke":
                    store.revoke("source:a")
                elif action == "commit":
                    accepted = store.commit(candidate)
                elif action == "check":
                    checked = store.unsafe_check(candidate)
                elif action == "register" and checked:
                    store.unsafe_register(candidate)
                elif action == "publish" and checked:
                    store.unsafe_publish(candidate)
                    accepted = True
                steps.append({"action": action, "state": store.snapshot()})
            publication = "commit" if mode == "atomic" else "publish"
            expected_accepted = schedule.index(publication) < schedule.index("revoke")
            actual = store.snapshot()
            oracle_match = accepted == expected_accepted and actual["live"] == []
            expected_counterexample = mode == "unsafe" and position in (2, 3)
            results.append({"mode": mode, "schedule": schedule, "accepted": accepted,
                            "reference_accepted": expected_accepted, "reference_final_live": [],
                            "reference_match": oracle_match, "expected_counterexample": expected_counterexample,
                            "pass": oracle_match != expected_counterexample,
                            "states": steps, "state": actual, "events": store.events})
    return results


def sha256(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(outdir: Path) -> dict:
    # Atomically reserve a new directory before executing; failed runs remain visible.
    outdir.mkdir(parents=True, exist_ok=False)
    manifest = {"utc_started": datetime.now(timezone.utc).isoformat(), "model_calls": 0,
                "api_cost_usd": 0, "python": platform.python_version(), "numpy": np.__version__,
                "baseline_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                            text=True).strip(),
                "source_sha256": {name: sha256(ROOT / name) for name in
                                  ["scripts/commit_epoch_probe.py", "scripts/state.py",
                                   "tests/test_commit_epoch_probe.py"]}}
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    try:
        named = named_scenarios()
        schedules = enumerated_schedules()
        for filename, records in [("named_scenarios.jsonl", named), ("schedules.jsonl", schedules)]:
            with (outdir / filename).open("x") as output:
                for record in records:
                    output.write(json.dumps(record, sort_keys=True) + "\n")
        summary = {"named_scenarios": len(named), "named_passed": sum(r["pass"] for r in named),
                   "threaded_named_scenarios": sum(r.get("threaded", False) for r in named),
                   "named_intentional_stale_controls": sum(bool(r["state"]["stale"]) for r in named),
                   "enumerated_schedules": len(schedules),
                   "atomic_schedules": sum(r["mode"] == "atomic" for r in schedules),
                   "atomic_reference_matches": sum(r["mode"] == "atomic" and r["reference_match"] for r in schedules),
                   "unsafe_schedules": sum(r["mode"] == "unsafe" for r in schedules),
                   "unsafe_counterexamples": sum(r["mode"] == "unsafe" and not r["reference_match"] for r in schedules),
                   "all_expected_outcomes": all(r["pass"] for r in named + schedules),
                   "model_calls": 0, "api_cost_usd": 0,
                   "sampling_unit": "controlled scenarios and finite event orders; not independent natural samples"}
        (outdir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        (outdir / "checksums.json").write_text(json.dumps({p.name: sha256(p) for p in sorted(outdir.iterdir())
                                                          if p.is_file()}, indent=2) + "\n")
        if not summary["all_expected_outcomes"]:
            raise AssertionError("probe produced an unexpected outcome; retain this run")
        return summary
    except BaseException as exc:
        (outdir / "failure.json").write_text(json.dumps({"type": type(exc).__name__, "message": str(exc)}) + "\n")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, required=True, help="new directory; existing paths are refused")
    print(json.dumps(run(parser.parse_args().outdir), indent=2))
