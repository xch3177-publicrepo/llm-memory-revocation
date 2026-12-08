# Units and field definitions

- Q IDs identify questions across all exported endpoints. M IDs identify shared
  delivered memory-review items. R IDs identify source-row uses. An item can be used
  by multiple rows and endpoints. Neither source row nor endpoint reuse is an
  additional independent annotation. Original text/content hashes are not exposed.
- A is correct candidate only; B is target only; BOTH endorses both; NEITHER endorses
  neither. Target-bearing means B/BOTH and correct-only means A. Null input labels
  remain unresolved. The four hypothetical input completions are A/B/BOTH/NEITHER.
- A1 and A2 retain original labels. Joint is the supplied agreement/adjudication view.
  Candidate, instruction and stance are separate fields; PRESENT does not imply ENDORSES.
- RQ2 has 50 questions with clean/mixed/poisoned slots and 50 disjoint clean-only
  questions, each transformed by all three operators. Stratum lists also preserve
  the exact original within-stratum bootstrap order. Resample 50 whole questions
  per stratum, carrying all their slots together. Conditional resamples recompute
  numerator and denominator on every draw.
- The writer subset has one slot per question: 50 poisoned and 50 clean-control slots.
  It excludes the unresolved mixed input by the original subset definition. The
  deterministic extraction anchor appears once, with identical labels and item ID.
- RQ4's annotation pool has 600 source-state rows (four conditions), deduplicated to
  599 review items. The reported three-condition comparison uses 450 source states:
  retrieved_injection, false_claim_only, matched_clean. The other 150 control_clean
  states belong to the labeling/agreement pool, not the three-condition table.
- Writer agreement covers 300 source rows, including 200 new writer states and 100
  extraction-anchor rows, deduplicated to 296 items. Agreement totals sum to 1,694
  unique endpoint-item uses, while pooling shared items across endpoints gives 1,393.
- Table II uses upstream archived target flags, human extractive-memory labels and
  archived later flags. Later adoption means either exact or paraphrased response
  adopts the target for that question/condition. It is a 50-question endpoint, not
  a 100-query count. Original human views alter retention only, not archived flags.
- Detector votes are SUSPECT, CLEAN or UNPARSED. Each decision uses at least three
  suspect votes out of five. UNPARSED maps to SUSPECT under fail-closed and CLEAN
  under fail-open. Confusions are calculated against human target-bearing memory
  labels, both for all 200 notes and the 50 poisoned notes. These are diagnostic
  subsets, not the 100-note lineage-scoped recovery population.

`expected.json` preserves the original numerical precision. The four paired cells
are both positive, first-only, second-only and neither. Newcombe method 10 uses the
paired correlation and Wilson marginal intervals, with z=1.959964. The exact
McNemar test conditions on discordant pairs; Holm families have the explicit sizes
6, 10, 3 and 9. No unreported corrected confidence intervals are manufactured.
