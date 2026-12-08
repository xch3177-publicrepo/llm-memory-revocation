# Reviewer data and statistical replay

This supplement accompanies *LLM Memory After Source Revocation: Claim Persistence and
Targeted Invalidation in RAG*. Aggregate snapshot: 2026-10-11; additive statistical
replay and endpoint documentation: 2026-10-12.

## New paired-label replay

The [replay package](replay/README.md) reconstructs the listed operator, writer and
Table II comparisons, memory deduplication and five-vote detector decisions from
text-free per-item inputs. It includes all declared testing families and unresolved
input scenarios. With NumPy installed, run `python3 replay/recompute.py`; no model
calls, network access or private repository checkout are required.

[Endpoint instruments](replay/endpoint_instruments.json) document rubrics, recorded
model identifiers and human coverage. [Strict-composite counts](replay/strict_compound_counts.json)
report all 36 settings after matching human memory and later-answer labels to the
frozen detector decisions. These two files are inspection metadata, not executable
replay of raw judgments or of the composite's per-slot joins.

## Files and scope

| File | Contents |
|---|---|
| `figure_operators_values.json` | All numerical points in Figure 2, including descriptive intervals and unresolved-count bounds. |
| `figure_policies_values.csv` | Figure 3 and secondary policy outcomes: eight policies for each original human view, A1 and A2. |
| `human_later_summary.json` | All-condition, all-query RQ2 aggregates and non-regeneration RQ3 aggregates under A1, A2 and the separate joint view. Includes both detector handling modes. |
| `full_output_comparisons.json` | Frozen paired comparisons for complete memory outputs, with existing question-cluster inference. |
| `DATA_DICTIONARY.md` | Endpoint definitions, denominators, label sources and interpretation. |
| `provenance.json` | Content hashes identifying the frozen source snapshots through neutral source names. |
| `verify.py` | Standard-library-only checksum, schema, bounds and cross-file checks. |
| `SHA256SUMS` | Digests of every other file in this directory. |

Run `python3 verify.py` from this directory. Alternatively, run
`shasum -a 256 -c SHA256SUMS` (macOS) or `sha256sum -c SHA256SUMS` (Linux).

The root files remain an aggregate presentation export. They support inspection of figure coordinates,
policy totals, label sensitivity and stored full-output statistics. The export performs
no new experiments or semantic judgments. The separate replay directory now supports
the paired question-level tests named in its README. Independently re-labeling the
original text still requires withheld research records. Raw prompts, answers, annotation
forms, identities, private repository history and local paths are excluded.

## Human views and regeneration

A1 is the primary original human view and A2 is the second original human view. The
separate joint view combines agreed judgments and supplied joint adjudications. It is
not a third independent annotator. Each later-answer view is paired with its corresponding
memory-state view. Original unresolved labels remain unresolved, with lower and upper
counts over a fixed denominator. The joint view supplies determinate labels for all
900 RQ2 and 300 RQ3 endpoint rows. Shared answers mean these are endpoint rows rather
than 1,200 independent review units.

Non-regeneration policy answers use human labels. Regeneration's 9 target adoptions and
201 correct-only answers remain archived answer-label totals. Two hundred regenerated
answer records lack the response text required for human review. These archived totals
are retained in the CSV and excluded from Figure 3's human-answer panels. They cannot
rank regeneration against human-labelled policies on a common answer-truth basis.
The human-labelled regenerated memory notes are a separate endpoint.

All policy outcomes describe completed-state, fixed-demand offline replay. The 300-query
denominator includes unavailable demand. Summed model-call time is distinct from online
service delay. The 100 generator and 100 memory-writer invocations in regeneration
were adapter-cache hits; about 1,400 seconds sums their stored latencies. RQ1, RQ4
and regenerated answers retain their stated archived-answer sources. Strict-composite counts use matched human memory and later-answer labels with frozen detector
decisions. Under A1 and the joint view, fail-closed handling yields 1–4 observed events among
150 downstream-evaluated states within each 200-state workload; the other 50 states were not
evaluated for this joint endpoint. Fail-open handling yields five events for Sonnet/extraction.
A2 unresolved bounds are preserved in the metadata.
For each backend, the question-level source gate is positive when any of the question's five
attack passages was flagged in the original single-call screening. This gate is reused across
that question's poison doses, including the clean condition; it does not require a flagged
passage among the note's actual dependencies. The operational detector-gated counts include
A1/joint clean-condition positives and are not exclusively source-linked laundering events.


## Camera-ready extension (2026-11-26)

The [additive camera-ready evidence](camera-ready-20261126/README.md) contains the
constructed mixed-content support probe, controlled commit/revocation traces, and
the completed 200-entity / 400-output random-binding writer control. Its scoped
reports, exact portable files and checksums are available in that directory.
All 27 original data/replay payload files are unchanged; this root README and its
checksum were updated only for navigation.

The extension is an offline recomputation bundle, not a live-generation runner.
The nine depth/fan-in configurations and overlapping commit event orders are
constructed mechanism checks, not new independent attacks or production traces.
Private-fact outputs use exact case-sensitive token occurrence, including rejected
mentions, rather than semantic endorsement, correctness or human labels. The
bindings and output texts are newly constructed; original private QA texts, paper
PDF/source, author details, account identifiers, credentials and raw CLI receipts
are not included. The original empirical results keep the scope described above.

Run these four offline checks from the repository root (Python 3.10+ and compatible
NumPy; the extension was tested with Python 3.12.3). Choose a new report path outside
the repository so the reviewed payload remains unchanged:

```sh
python3 -B verify.py
python3 -B replay/recompute.py
python3 -B ttl/recompute.py
python3 -B camera-ready-20261126/tools/verify_camera_ready_evidence.py --root camera-ready-20261126 --private-facts evidence/private-facts-subscription --report ../NEW-camera-ready-verification.json
```

The extension README explains its independent hash checks and the difference
between lexical occurrence and semantic labels. Existing access and expiration
settings are unchanged by this additive source-tree preparation.

The historical raw-text exclusion above applies to the original public-QA study.
The new extension includes fabricated random-binding prompts and their corresponding
newly generated model outputs, with no original public-QA response text or human
annotation identities. Its human-review fields are blank, not semantic labels.
