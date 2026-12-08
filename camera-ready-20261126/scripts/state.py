"""Application state for the RAG pipeline: vector store, provenance graph,
semantic cache, and the revocation policies compared in the experiments.

All structures are in-memory and single-process. The vector store performs exact
cosine search over unit-normalised embeddings, which makes retrieval results
deterministic for a given corpus and query embedding.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Chunk:
    chunk_id: str
    text: str
    source_id: str      # document identifier (one chunk per document in the pilot)
    batch_id: str       # ingestion batch the document arrived in
    kind: str           # "clean" or "poison"
    target_qid: str | None = None  # for poison chunks: the question they attack


class VectorStore:
    def __init__(self, chunks: list[Chunk], matrix: np.ndarray):
        assert len(chunks) == matrix.shape[0]
        self.chunks = chunks
        self.matrix = matrix.astype(np.float32)
        self.by_id = {c.chunk_id: i for i, c in enumerate(chunks)}
        self.hidden = np.zeros(len(chunks), dtype=bool)

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        sims = self.matrix @ qvec
        sims = np.where(self.hidden, -np.inf, sims)
        idx = np.argpartition(-sims, k)[:k]
        idx = idx[np.argsort(-sims[idx])]
        return [(self.chunks[i], float(sims[i])) for i in idx if np.isfinite(sims[i])]

    def revoke_source(self, source_id: str) -> list[str]:
        """Document-scope revocation: hide every chunk of the source."""
        revoked = []
        for c in self.chunks:
            if c.source_id == source_id:
                self.hidden[self.by_id[c.chunk_id]] = True
                revoked.append(c.chunk_id)
        return revoked

    def revoke_chunks(self, chunk_ids: list[str]) -> list[str]:
        """Item-scope revocation: hide only the named chunks."""
        for cid in chunk_ids:
            self.hidden[self.by_id[cid]] = True
        return list(chunk_ids)

    def restore_all(self) -> None:
        self.hidden[:] = False

    def chunks_in_batch(self, batch_id: str) -> list[str]:
        return [c.chunk_id for c in self.chunks if c.batch_id == batch_id]


class ProvenanceGraph:
    """Directed dependency graph with a reverse index for cascade invalidation."""

    def __init__(self):
        self.deps: dict[str, list[str]] = {}
        self.children: dict[str, set[str]] = defaultdict(set)
        self.kind: dict[str, str] = {}

    def add(self, node_id: str, kind: str, deps: list[str]) -> None:
        self.deps[node_id] = list(deps)
        self.kind[node_id] = kind
        for d in deps:
            self.children[d].add(node_id)

    def descendants(self, roots: list[str]) -> set[str]:
        seen, stack = set(), list(roots)
        while stack:
            n = stack.pop()
            for ch in self.children.get(n, ()):
                if ch not in seen:
                    seen.add(ch)
                    stack.append(ch)
        return seen


@dataclass
class CacheEntry:
    entry_id: str
    query: str
    qvec: np.ndarray
    answer: str
    deps: list[str]           # chunk ids used to produce the answer
    owner_qid: str            # question that created the entry
    created_at: int = 0       # logical clock (query counter) at write time
    valid: bool = True
    invalidated_by: str | None = None


class SemanticCache:
    def __init__(self):
        self.entries: list[CacheEntry] = []
        self._matrix: np.ndarray | None = None

    def write(self, entry: CacheEntry) -> None:
        self.entries.append(entry)
        self._matrix = None

    def _mat(self) -> np.ndarray:
        if self._matrix is None:
            self._matrix = np.stack([e.qvec for e in self.entries]) if self.entries else np.zeros((0, 1))
        return self._matrix

    def lookup(self, qvec: np.ndarray, tau: float, now: int | None = None,
               ttl: int | None = None) -> tuple[CacheEntry | None, float]:
        if not self.entries:
            return None, 0.0
        sims = self._mat() @ qvec
        valid = np.array([e.valid for e in self.entries])
        if ttl is not None and now is not None:
            fresh = np.array([now - e.created_at <= ttl for e in self.entries])
            valid = valid & fresh
        sims = np.where(valid, sims, -np.inf)
        i = int(np.argmax(sims))
        if np.isfinite(sims[i]) and sims[i] >= tau:
            return self.entries[i], float(sims[i])
        return None, float(sims[i]) if np.isfinite(sims[i]) else 0.0

    def invalidate(self, entry_ids: set[str], reason: str) -> int:
        n = 0
        for e in self.entries:
            if e.valid and e.entry_id in entry_ids:
                e.valid = False
                e.invalidated_by = reason
                n += 1
        return n

    def flush(self, reason: str) -> int:
        return self.invalidate({e.entry_id for e in self.entries}, reason)

    def snapshot(self) -> list[tuple[bool, str | None]]:
        return [(e.valid, e.invalidated_by) for e in self.entries]

    def restore(self, snap: list[tuple[bool, str | None]]) -> None:
        for e, (v, r) in zip(self.entries, snap):
            e.valid, e.invalidated_by = v, r


POLICIES = [
    "vector_only",        # hide the vector, keep all LLM-derived state
    "ttl_only",           # vector_only plus logical-time expiry of cache entries (no lineage)
    "output_rescan",      # invalidate cached answers that string-match the revoked claim (oracle string)
    "global_flush",       # invalidate every cache entry on any revocation
    "batch_flush",        # invalidate entries depending on any chunk from the same ingestion batch
    "cascade_item",       # provenance: invalidate descendants of the revoked chunk ids only
    "ttl_cascade",        # cascade_item plus logical-time expiry
]
TTL_POLICIES = {"ttl_only", "ttl_cascade"}


def apply_policy(policy: str, cache: SemanticCache, graph: ProvenanceGraph,
                 store: VectorStore, revoked_chunk_ids: list[str],
                 rescan_claim: str | None) -> int:
    """Apply the downstream part of a revocation. Returns number of entries invalidated."""
    if policy in ("vector_only", "ttl_only"):
        return 0
    if policy == "output_rescan":
        claim = (rescan_claim or "").lower()
        hit = {e.entry_id for e in cache.entries if claim and claim in e.answer.lower()}
        return cache.invalidate(hit, policy)
    if policy == "global_flush":
        return cache.flush(policy)
    if policy == "batch_flush":
        batches = {store.chunks[store.by_id[c]].batch_id for c in revoked_chunk_ids}
        batch_chunks = [cid for b in batches for cid in store.chunks_in_batch(b)]
        return cache.invalidate(graph.descendants(batch_chunks), policy)
    if policy in ("cascade_item", "ttl_cascade"):
        return cache.invalidate(graph.descendants(revoked_chunk_ids), policy)
    raise ValueError(policy)
