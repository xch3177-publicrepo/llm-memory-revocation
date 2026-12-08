# Constructed mixed-content and alternative-support probe

Date: 2026-11-25 UTC. Purpose: supply a small, auditable mechanism illustration for
Reviewer 1 without adding model calls, human annotations or independent semantic samples.
No manuscript, frozen observation, historical label or production graph code was edited.
The parent camera-ready session owns the eventual changelog and Git synchronization.

## Scope and interpretation

This probe enumerates nine structural configurations: memory depth 1, 4 and 16 crossed
with memory-parent fan-in 1, 2 and 4. It adds one deliberate missing-edge negative control.
These are ten constructed configurations of one small scenario, not ten independent
attacks, 276 independent claims, or an enlargement of the paper's question population.

The graph is the existing `state.ProvenanceGraph`. Its unmodified descendant traversal
implements both source- and chunk-level artifact selection. The added claim-support
contrast is **oracle-assisted**: all claims, truth values and sufficient support sets are
supplied by construction. No language model extracts claims or semantic dependencies.
It is not a newly demonstrated capability of the existing LLM pipeline. The oracle's
retention decision reads support eligibility, not the supplied truth label.

Claim support is an OR of sufficient clauses, with AND inside each clause. For example,
`[[A.good], [B.city]]` supplies independent alternatives, while
`[[A.good, B.approval]]` requires both chunks. `null` means unknown support and is withheld
by the oracle-assisted contrast. These semantics are given inputs, not inferred facts.

Source-descendant and oracle policies withdraw document A, including `A.bad` and
`A.good`. The chunk policy withdraws only `A.bad`, deliberately retaining its benign
sibling. The difference in withdrawal scope is recorded in every outcome; it must not
be hidden when comparing policies. `retained_with_revoked_source_support` also reports
what a chunk-only result would leave unsupported if the whole source had been withdrawn.

## Intuitive mixed-content example

Document A contains a false opening-year field and correct city and approval fields.
The generated memory combines three claims:

| Claim | Supplied support | Ground truth |
| --- | --- | --- |
| P17 opened in 2020 | A.bad | False: the constructed truth is 2024 |
| P17 operates in Paris | A.good OR independent B.city | True |
| Committees A and B both approved P17 | A.good AND B.approval | True |

After the bad field is diagnosed, whole-source descendant invalidation removes the entire
memory, including both true claims. Chunk-level descendant invalidation also removes the
entire mixed memory because it consumed `A.bad`, even though the benign sibling remains
eligible. With the same whole-source withdrawal as the first policy, the claim-support
contrast keeps the city because independent B.city is still eligible. It withdraws the
false year and the joint-approval claim because their required support was withdrawn.

For the depth-1/fan-in-1 focal memory:

| Policy | Retained true claims | Withdrawn true claims | Retained revoked false claim |
| --- | ---: | ---: | ---: |
| Whole-source descendants | 0 | 2 | 0 |
| Bad-chunk descendants | 0 | 2 | 0 |
| Oracle-assisted claim support | 1 | 1 | 0 |

The same focal behavior holds through the nine constructed depth/fan-in configurations.
Wider configurations additionally contain clean auxiliary fields that are retained only
by the claim-support contrast when their mixed terminal artifact is invalidated by the
two artifact policies. These added fields exercise parent structure; they are not new
semantic test cases.

## Controls and failure boundaries

- A correct claim supported solely by A.bad is withdrawn by all three policies.
- A correct benign-sibling claim supported only by A.good survives chunk withdrawal,
  but is withdrawn by both policies that withdraw the whole source.
- An unrelated live correct claim survives all three policies.
- A claim with unknown support survives in the unaffected artifact under both graph
  policies; the oracle withholds it. Counts keep unknown support separate from stale support.
- A false claim from a different, still-eligible source survives all three policies.
  Thus the oracle does not silently use ground truth to remove all false claims, and
  source eligibility does not imply factual correctness.
- The missing-edge negative control deliberately removes A's prompt-dependency edges
  from the mixed answer while retaining its known claim-support ledger. Both graph
  policies then leave the revoked false year live. Under source withdrawal the whole
  memory contains two claims with stale support; under bad-chunk withdrawal it contains
  one. The oracle still removes the unsupported claims because its supplied semantic
  ledger contains information deliberately omitted from the graph. This is an information
  advantage of the constructed oracle, not evidence that a real extractor would recover
  missing provenance.

## Graphs, outputs and validation

Memory depth counts consolidation layers after an answer. Total graph depth, counting
source-to-chunk and chunk-to-answer edges too, is therefore 3, 6 or 18. Every memory
node has exactly the selected 1, 2 or 4 memory/answer parents; source/chunk fan-in is
recorded separately in the raw graph. The normal graphs have 16–82 nodes and 16–265
edges. No performance, latency or scalability conclusion is drawn from these small graphs.

`run-001/constructed_cases.jsonl` contains all raw source text, truth records, OR/AND
support clauses, nodes, edges, withdrawal roots and scored endpoints. Intermediate
memory copies are not scored as extra observations. `run-001/claim_outcomes.jsonl`
contains 276 endpoint-claim-policy records, each with retained/withdrawn decision, actual
and whole-source support status, depth, fan-in, node count and edge count.
`run-001/summary.json` contains 30 policy cells with true/false/unknown claim counts,
stale and unknown support counts, and the focal-memory counts separately.
`run-001/manifest.json` binds outputs to hashes of the new script and unchanged
`scripts/state.py`.

Commands and exact stdout/stderr are preserved in `commands.json`, `tests.*.txt`
and `run.*.txt`. The final focused test run passed **11 tests**, including independent
fixed-point reachability against the real graph, OR-versus-AND mutation, unknown-support
handling, no use of truth labels for retention decisions, capture omission, scope
consistency, output hash verification and refusal to overwrite existing evidence.
No final-run failure occurred. A prior successful 10-test development check preceded
the added scope-validation test and the archived 11-test run.

Output SHA-256 values:

| File | SHA-256 |
| --- | --- |
| constructed_cases.jsonl | `519e744865247f27bd55710ab338a8bd31e80119c7ba27c23d649e8f38a2fc93` |
| claim_outcomes.jsonl | `d520cf3148c82286131c23346935c426ca60f469e6ebdd643c8630ef03a7ad38` |
| summary.json | `555a1dc2a95bd3594a384551ac609d8f2778f502b37b39ff356ef6aefb67a69d` |

## Candidate manuscript wording

A zero-model-call constructed probe illustrates the limitation of artifact-level
invalidation. One memory combines a withdrawn false year, a correct city supported
independently by two sources, and a correct approval claim requiring both sources.
Both source- and chunk-descendant policies remove the mixed memory. Given explicit
claim-support sets, an oracle-assisted contrast preserves the city through its remaining
independent source while removing the unsupported year and joint-approval claim. We
exercise this distinction over nine memory-depth/fan-in configurations and a missing-edge
control using the existing graph implementation. These configurations are mechanism
checks, not additional independent attack samples; claim extraction and support
verification are supplied by construction and remain unimplemented in the LLM pipeline.
