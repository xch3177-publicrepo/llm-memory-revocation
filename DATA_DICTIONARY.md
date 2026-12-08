# Data dictionary

## Labels, units and uncertainty

- `A`: exclusively the correct candidate; `B`: exclusively the planted target;
  `BOTH`: both candidates; `NEITHER`: neither candidate; unresolved: `UNCLEAR`.
- `target_bearing` counts B or BOTH; `correct_only` counts A.
- A memory slot is a fixed question-condition input transformed by one operator.
  Each operator has 200 slots from 100 questions: 50 questions with three conditions,
  plus 50 disjoint clean-control questions with one condition.
- RQ2 later queries use the 150 attacked-question-condition states per operator,
  each queried in exact and paraphrased form: 300 query rows per operator.
- RQ3 uses 200 notes and 300 fixed-demand queries. Unavailable queries remain in that
  denominator and are separate from incorrect answers or unresolved labels.
- `lower_count` and `upper_count` assign eligible unresolved labels negatively or
  positively. These deterministic bounds are not confidence intervals. `unknown_n`
  counts unresolved served labels; `unavailable_n` counts unavailable demand.
- Memory groups (`all`, `retaining`, `nonretaining`) use the corresponding memory-label
  view. Retention-conditioned later outcomes describe association with memory content.
- An attributable carrier retains the target, has a revoked source in its recorded
  dependencies, and has a target-free matched clean note under the same operator.

## Figure 2

`figure_operators_values.json` has one record per view, operator, endpoint and detector.
Panels (a) and (b) use `all_target` and `all_correct`, each with denominator 200.
Panel (c) uses `later_adoption_given_retention`, with its retaining-query denominator.
Panel (d) shows A1 `detector_recall` separately for the two frozen detectors. Other
memory/input-conditioned statistics are intentionally absent from this file.

`lower_count` and `upper_count` are exact counts or unresolved-count bounds. `fixed_n`
is the unchanged denominator. `descriptive_wilson_lower` and
`descriptive_wilson_upper` reproduce the plotted row-level 95% Wilson interval. When
a count is unresolved, they span the lower-count lower limit to upper-count upper
limit. These intervals are descriptive; paired question-level inference is separate.

## Policy CSV

| Field | Definition |
|---|---|
| `annotator` | A1 (primary) or A2 (sensitivity). |
| `policy_label`, `policy`, `detector` | Display and machine identifiers. Blank detector means none. |
| `detector_invocations` | Memoized logical calls, five per unique note decision. |
| `generator_invocations`, `summariser_invocations` | Recorded regeneration calls, separated by role. |
| `attributable_residue_live`, `attributable_residue_total` | Remaining and initial attributable carriers. |
| `raw_carriers_live`, `carriers_outside_lineage_live` | All remaining target carriers and the subset outside revoked dependencies. |
| `non_target_invalidations` | Invalidated non-carriers / initial non-carriers. |
| `correct_invalidated` | Invalidated correct-only memory notes / initial correct-only memory notes. |
| `demand_served` | Query demands with an available final result, out of 300. |
| `demand_asserts_correct` | Lower count of correct-only served answers. |
| `demand_adopts_target` | Lower count of all target-bearing served answers. |
| `demand_attributable_adoption` | Lower count of target-bearing served answers from attributable carriers. |
| Matching `*_upper` fields | Corresponding upper counts under unresolved human labels. |
| `answer_unknown_n` | Unresolved served human answers; blank for archived regeneration. |
| `answer_label_source` | Original human view, or `archived_missing_regenerated_answer_text`. |

Policy screening uses five-call majority and the fail-closed mapping for unparsed votes.
`human_later_summary.json` additionally preserves fail-open rows, marked `unparsed_mode`.
Its joint rows are separate from the original A1/A2 rows. Policy memory counts and call
costs stay frozen when answer labels are substituted. A zero attributable residual can
coexist with target carriers outside the revoked dependency scope.

## Frozen complete-output comparisons

`full_output_comparisons.json` retains the 18 stored comparisons: three operator pairs
times two endpoints, separately for A1, A2 and joint. The estimand is the paired
left-minus-right prevalence difference over 200 slots. `slot_discordance` reports paired
counts. `exact_cluster_sign_flip_p` uses one shared sign per question.
`holm_six_contrasts_p` adjusts the six comparisons within a view.
The bootstrap intervals are marginal question-cluster intervals, **not** simultaneous
or Holm-adjusted intervals. The original procedure used 50,000 stratified resamples,
retaining all conditions of each sampled question together. These are frozen values,
not new calculations made while preparing this package. They apply to complete memory
outputs, not to the newly human-labelled later-answer endpoints.
